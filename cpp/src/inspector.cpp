#include "visionqc/inspector.hpp"

#include <opencv2/imgproc.hpp>

#include <algorithm>
#include <cmath>
#include <limits>
#include <stdexcept>

namespace visionqc {
namespace {

constexpr double kFineVoxel = 0.5, kCoarseVoxel = 1.5;
constexpr double kFineRadius = 1.0, kCoarseRadius = 3.0;  // bán kính ghép cặp ICP
constexpr double kMaxDistance = 3.0;  // để vài điểm nhiễu xa không chi phối điểm số
constexpr int kSmoothPixels = 15;
constexpr int kCutPixels = 9;  // phần thiếu nhìn thấy được ít nhiễu hơn nên dùng cửa sổ nhỏ
constexpr int kSplatRadius = 2;  // lấp khe giữa các điểm mẫu (0,5 mm ~ 3 pixel)

// Giới hạn đầu vào, chọn trên 322 mẫu tốt của train + validation.
constexpr double kMinValidShare = 0.5;    // mẫu tốt: ≥ 0,98
constexpr double kMinObjectHeight = 4.0;  // mặt khay gợn tới 2,9 mm
constexpr std::size_t kMinObjectPixels = 50;  // cụm nhỏ hơn là điểm bay

// Phân vị nội suy tuyến tính, như numpy.percentile.
double quantile(std::vector<double> values, double q) {
    const double position = q * double(values.size() - 1);
    const std::size_t low = static_cast<std::size_t>(position);
    std::nth_element(values.begin(), values.begin() + low, values.end());
    const double at_low = values[low];
    if (low + 1 == values.size()) return at_low;
    const double next = *std::min_element(values.begin() + low + 1, values.end());
    return at_low + (position - double(low)) * (next - at_low);
}

bool is_object(const Scene& scene, const std::vector<int>& cluster) {
    if (cluster.size() < kMinObjectPixels) return false;
    std::vector<double> heights;
    for (const int i : cluster) heights.push_back(scene.points(2, i));
    return quantile(std::move(heights), 0.95) > kMinObjectHeight;
}

// Phần điểm bị mất so với vật: mất rải rác giữa các pixel của vật trên cùng một
// hàng, hoặc mảng trống lớn nhất trong ảnh (có thể che một đầu vật hay vật lạ).
double missing_share(const cv::Mat1b& mask, const cv::Mat1b& valid) {
    int span = 0, holes = 0;
    for (int row = 0; row < mask.rows; ++row) {
        int first = 0, last = mask.cols - 1;
        while (first < mask.cols && !mask(row, first)) ++first;
        while (last > first && !mask(row, last)) --last;
        for (int col = first; col <= last && col < mask.cols; ++col) {
            ++span;
            holes += !valid(row, col);
        }
    }
    // Bỏ các đốm hẹp hơn 3 pixel, nếu không khay lấm tấm sẽ nối thành một mảng lớn.
    cv::Mat1b lost;
    cv::morphologyEx(valid == 0, lost, cv::MORPH_OPEN, cv::Mat1b::ones(3, 3));
    cv::Mat labels, stats, centers;
    const int count = cv::connectedComponentsWithStats(lost, labels, stats, centers, 8);
    int largest = 0;
    for (int i = 1; i < count; ++i) {
        largest = std::max(largest, stats.at<int>(i, cv::CC_STAT_AREA));
    }
    return std::max(double(holes) / span, double(largest) / cv::countNonZero(mask));
}

// Lý do không thể đo, rỗng nếu đầu vào bình thường.
std::string input_problem(const Scene& scene, const Limits& limits) {
    const std::vector<int>* part = nullptr;
    for (const auto& cluster : scene.clusters) {
        if (!is_object(scene, cluster)) continue;
        if (part) return "extra_object";
        part = &cluster;
    }
    if (!part) return "no_part";
    const cv::Mat1b mask = scene.mask(*part);
    if (cv::countNonZero(mask.row(0)) || cv::countNonZero(mask.row(mask.rows - 1)) ||
        cv::countNonZero(mask.col(0)) || cv::countNonZero(mask.col(mask.cols - 1))) {
        return "part_out_of_view";
    }
    return missing_share(mask, scene.valid) > limits.max_missing_share ? "missing_points"
                                                                : "";
}

// Đưa tâm vật về gốc và trục dài về trục x.
Eigen::Matrix4d canonical_pose(const Points& points) {
    const Eigen::Vector2d center = points.topRows<2>().rowwise().mean();
    const Eigen::Matrix2Xd offset = points.topRows<2>().colwise() - center;
    const Eigen::Matrix2d covariance = offset * offset.transpose();
    Eigen::Vector2d axis =
        Eigen::SelfAdjointEigenSolver<Eigen::Matrix2d>(covariance).eigenvectors().col(1);
    // Cùng chiều với LAPACK (đã đối chiếu trên 452 mẫu), để lưới voxel trùng bản Python.
    const bool along_x = covariance(0, 0) >= covariance(1, 1);
    if (along_x ? axis.x() > 0 : axis.y() < 0) axis = -axis;
    Eigen::Matrix4d pose = Eigen::Matrix4d::Identity();
    pose.topLeftCorner<2, 2>() << axis.x(), axis.y(), -axis.y(), axis.x();
    pose.topRightCorner<2, 1>() = -pose.topLeftCorner<2, 2>() * center;
    return pose;
}

Eigen::VectorXd distances(const Points& source, const NearestNeighbor& target) {
    const std::vector<double> squared = target.nearest(source).squared;
    return Eigen::Map<const Eigen::VectorXd>(squared.data(), source.cols())
        .cwiseSqrt()
        .cwiseMin(kMaxDistance);
}

struct Fit {
    const Template* reference;
    Eigen::Matrix4d pose;
    double error;
};

// Khớp thô với mọi mẫu, trả về các mẫu giống nhất kèm phép biến đổi.
std::vector<Fit> nearest_templates(const Points& part, const Model& model) {
    const Points coarse = downsample(part, kCoarseVoxel);
    std::vector<Fit> fits(model.templates.size());
#pragma omp parallel for schedule(dynamic)
    for (std::size_t i = 0; i < fits.size(); ++i) {
        const Template& reference = model.templates[i];
        fits[i].error = std::numeric_limits<double>::infinity();
        // Trục dài không phân biệt đầu/đuôi nên thử cả hai chiều, chỉ giữ chiều
        // khớp hơn: tư thế ngược có thể che mất phần bị thiếu.
        for (const double sign : {1.0, -1.0}) {
            const Eigen::Matrix4d initial =
                Eigen::Vector4d(sign, sign, 1, 1).asDiagonal().toDenseMatrix();
            const Eigen::Matrix4d pose = icp(coarse, reference.coarse, kCoarseRadius, initial);
            const Points moved = transform(pose, coarse);
            const double error =
                distances(moved, reference.coarse).mean() +
                distances(reference.coarse.points(), NearestNeighbor(moved)).mean();
            if (error < fits[i].error) fits[i] = {&reference, pose, error};
        }
    }
    std::stable_sort(fits.begin(), fits.end(),
                     [](const Fit& a, const Fit& b) { return a.error < b.error; });
    fits.resize(std::min(fits.size(), std::size_t(model.nearest)));
    return fits;
}

// Phép affine điểm (x, y, z, 1) → pixel (hàng, cột).
// Đơn giản hoá: xấp xỉ affine; dùng thông số camera nếu vật cao
Eigen::Matrix<double, 2, 4> fit_pixels(const Points& points,
                                       const std::vector<cv::Point>& pixels) {
    Eigen::Matrix4d lhs = Eigen::Matrix4d::Zero();
    Eigen::Matrix<double, 4, 2> rhs = Eigen::Matrix<double, 4, 2>::Zero();
    for (Eigen::Index i = 0; i < points.cols(); ++i) {
        const Eigen::Vector4d row = points.col(i).homogeneous();
        lhs += row * row.transpose();
        rhs += row * Eigen::RowVector2d(pixels[i].y, pixels[i].x);
    }
    return lhs.ldlt().solve(rhs).transpose();
}

// Vẽ giá trị lên ảnh, mỗi điểm phủ một ô vuông nhỏ, lấy giá trị lớn nhất.
cv::Mat1d splat(const Eigen::Matrix2Xd& pixels, const Eigen::VectorXd& values, cv::Size size) {
    cv::Mat1d image = cv::Mat1d::zeros(size);
    for (Eigen::Index i = 0; i < pixels.cols(); ++i) {
        const int row = int(std::nearbyint(pixels(0, i)));
        const int col = int(std::nearbyint(pixels(1, i)));
        for (int r = std::max(row - kSplatRadius, 0);
             r <= std::min(row + kSplatRadius, size.height - 1); ++r) {
            for (int c = std::max(col - kSplatRadius, 0);
                 c <= std::min(col + kSplatRadius, size.width - 1); ++c) {
                image(r, c) = std::max(image(r, c), values[i]);
            }
        }
    }
    return image;
}

cv::Mat1d smooth(const cv::Mat1d& image, int size) {
    cv::Mat1d out;
    cv::boxFilter(image, out, CV_64F, {size, size}, {-1, -1}, true, cv::BORDER_CONSTANT);
    return cv::max(out, 0.0);  // sai số cộng dồn có thể cho giá trị âm cực nhỏ
}

// Bản đồ sai lệch (mm), đo hai chiều: vật → mẫu bắt phần thừa hoặc biến dạng,
// mẫu → vật bắt phần bị thiếu. Mỗi vị trí lấy sai lệch nhỏ nhất trong các mẫu
// gần nhất, vì chỉ cần giống một mẫu tốt là đủ.
//
// Phần thiếu tách làm hai: "khuyết" là chỗ đo được thấp hơn mẫu, "mất" là chỗ
// cảm biến không trả về điểm. Chỗ đo được cao hơn điểm mẫu nghĩa là điểm mẫu
// bị che trong lần chụp này, không phải thiếu vật liệu.
cv::Mat1d deviation_map(const Scene& scene, const Model& model) {
    const std::vector<int>& index = scene.clusters.front();
    const Points points =
        transform(canonical_pose(select(scene.points, index)), scene.points);
    const Points part = select(points, index);
    const Points fine = downsample(part, kFineVoxel);
    const Eigen::Matrix<double, 2, 4> to_pixel = fit_pixels(points, scene.pixels);

    cv::Mat1d height(scene.valid.size(), std::numeric_limits<double>::quiet_NaN());
    for (std::size_t i = 0; i < scene.pixels.size(); ++i) {
        height(scene.pixels[i]) = points(2, Eigen::Index(i));
    }

    const std::vector<Fit> fits = nearest_templates(part, model);
    std::vector<Eigen::VectorXd> extra(fits.size());
    std::vector<cv::Mat1d> cuts(fits.size()), losses(fits.size());
#pragma omp parallel for schedule(dynamic)
    for (std::size_t i = 0; i < fits.size(); ++i) {
        const NearestNeighbor& reference = fits[i].reference->fine;
        const Eigen::Matrix4d pose = icp(fine, reference, kFineRadius, fits[i].pose);
        const Points moved = transform(pose, part);
        extra[i] = distances(moved, reference);
        const Points back = transform(pose.inverse(), reference.points());
        const Eigen::Matrix2Xd pixels = to_pixel * back.colwise().homogeneous();
        Eigen::VectorXd cut = distances(reference.points(), NearestNeighbor(moved));
        Eigen::VectorXd lost = Eigen::VectorXd::Zero(cut.size());
        for (Eigen::Index k = 0; k < cut.size(); ++k) {
            const double row = std::clamp(std::nearbyint(pixels(0, k)), 0.0, height.rows - 1.0);
            const double col = std::clamp(std::nearbyint(pixels(1, k)), 0.0, height.cols - 1.0);
            const double measured = height(int(row), int(col));
            if (std::isnan(measured)) {
                std::swap(cut[k], lost[k]);
            } else {
                cut[k] = std::min(cut[k], std::max(back(2, k) - measured, 0.0));
            }
        }
        cuts[i] = splat(pixels, cut, scene.valid.size());
        losses[i] = splat(pixels, lost, scene.valid.size());
    }
    for (std::size_t i = 1; i < fits.size(); ++i) {
        extra[0] = extra[0].cwiseMin(extra[i]);
        cuts[0] = cv::min(cuts[0], cuts[i]);
        losses[0] = cv::min(losses[0], losses[i]);
    }
    cv::Mat1d extra_map = cv::Mat1d::zeros(scene.valid.size());
    for (std::size_t i = 0; i < index.size(); ++i) {
        extra_map(scene.pixels[index[i]]) = extra[0][Eigen::Index(i)];
    }
    cv::Mat1d heat = cv::max(smooth(extra_map, kSmoothPixels), smooth(cuts[0], kCutPixels));
    return cv::max(heat, smooth(losses[0], kSmoothPixels));
}

// Khoảng cách trung vị giữa hai pixel kề nhau trên mặt nền.
double pixel_mm(const Scene& scene) {
    std::vector<double> steps;
    for (std::size_t i = 1; i < scene.pixels.size(); ++i) {
        if (scene.pixels[i] - scene.pixels[i - 1] == cv::Point(1, 0)) {
            steps.push_back((scene.points.col(i) - scene.points.col(i - 1)).head<2>().norm());
        }
    }
    return quantile(std::move(steps), 0.5);
}

}  // namespace

const char* to_string(Verdict verdict) {
    switch (verdict) {
        case Verdict::OK: return "OK";
        case Verdict::REVIEW: return "REVIEW";
        case Verdict::NG: return "NG";
        default: return "UNMEASURABLE";
    }
}

Template make_template(const cv::Mat3f& xyz_m, const Limits& limits) {
    const Scene scene = read_scene(xyz_m, limits);
    // Mẫu tham chiếu hỏng sẽ khiến sản phẩm hỏng giống nó được báo OK.
    if (const std::string problem = input_problem(scene, limits); !problem.empty()) {
        throw std::invalid_argument("Không dùng làm mẫu tham chiếu được: " + problem);
    }
    Points part = select(scene.points, scene.clusters.front());
    part = transform(canonical_pose(part), part);
    return {NearestNeighbor(downsample(part, kFineVoxel)),
            NearestNeighbor(downsample(part, kCoarseVoxel))};
}

std::vector<Defect> find_defects(const cv::Mat1d& heat, double threshold, double pixel_mm) {
    cv::Mat1i labels;
    cv::Mat stats, centers;
    const int count =
        cv::connectedComponentsWithStats(heat > threshold, labels, stats, centers, 8);
    std::vector<Defect> defects(count - 1, Defect{0, 0, -1.0, 0.0});
    for (int row = 0; row < heat.rows; ++row) {
        for (int col = 0; col < heat.cols; ++col) {
            if (labels(row, col) == 0) continue;
            Defect& defect = defects[labels(row, col) - 1];
            if (heat(row, col) > defect.peak_mm) {
                defect.row = row;
                defect.col = col;
                defect.peak_mm = heat(row, col);
            }
        }
    }
    for (int i = 1; i < count; ++i) {
        defects[i - 1].size_mm =
            2.0 * std::sqrt(stats.at<int>(i, cv::CC_STAT_AREA) / CV_PI) * pixel_mm;
    }
    std::stable_sort(defects.begin(), defects.end(),
                     [](const Defect& a, const Defect& b) { return a.peak_mm > b.peak_mm; });
    return defects;
}

void check_model(const Model& model) {
    if (model.templates.empty()) throw std::invalid_argument("Mô hình không có mẫu tham chiếu");
    if (model.nearest < 1) throw std::invalid_argument("Số mẫu khớp tinh phải từ 1 trở lên");
    // NaN phải bị chặn ở đây: "sai lệch > NaN" luôn sai nên lỗi nào cũng thành OK.
    if (!model.threshold_mm || !std::isfinite(*model.threshold_mm) || *model.threshold_mm <= 0) {
        throw std::invalid_argument("Thiếu ngưỡng NG hợp lệ (mm, lớn hơn 0)");
    }
    if (model.review_mm && !(*model.review_mm > 0 && *model.review_mm <= *model.threshold_mm)) {
        throw std::invalid_argument("Ngưỡng xem lại phải lớn hơn 0 và không vượt ngưỡng NG");
    }
    if (!(model.limits.cluster_radius_mm > 0) || !(model.limits.max_missing_share > 0) ||
        !(model.limits.min_height_mm > 0)) {
        throw std::invalid_argument("Giới hạn đầu vào của mô hình phải lớn hơn 0");
    }
}

Inspection inspect(const cv::Mat3f& xyz_m, const Model& model) {
    check_model(model);
    const auto unmeasurable = [](std::string reason) {
        return Inspection{Verdict::UNMEASURABLE, std::move(reason), {}, {}, {}};
    };
    const Scene scene = read_scene(xyz_m, model.limits);
    if (double(scene.pixels.size()) < kMinValidShare * double(xyz_m.total()) || xyz_m.empty()) {
        return unmeasurable("missing_points");
    }
    if (std::string problem = input_problem(scene, model.limits); !problem.empty()) {
        return unmeasurable(std::move(problem));
    }
    Inspection result{Verdict::OK, "", {}, {}, deviation_map(scene, model)};
    double score = 0;
    cv::minMaxLoc(result.heat, nullptr, &score);
    result.score_mm = score;
    result.defects = find_defects(
        result.heat, model.review_mm.value_or(*model.threshold_mm), pixel_mm(scene));
    if (score > *model.threshold_mm) {
        result.verdict = Verdict::NG;
        result.reason = "deviation";
    } else if (!result.defects.empty()) {
        result.verdict = Verdict::REVIEW;
        result.reason = "near_limit";
    }
    return result;
}

}  // namespace visionqc
