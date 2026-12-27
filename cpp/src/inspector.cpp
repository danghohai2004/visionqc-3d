#include "visionqc/inspector.hpp"

#include <opencv2/imgproc.hpp>

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <functional>
#include <limits>
#include <numeric>
#include <stdexcept>

namespace visionqc {
namespace {

constexpr double kFineVoxel = 0.5, kCoarseVoxel = 1.5;
constexpr int kAlignEvery = 4;  // khớp tinh chỉ cần một phần tư số điểm; đo thì dùng đủ điểm
constexpr double kFineRadius = 1.0, kCoarseRadius = 3.0;  // bán kính ghép cặp ICP
constexpr double kFineCell = 0.5, kCoarseCell = 1.0;      // ô của bảng tra điểm gần nhất
constexpr double kMaxDistance = 3.0;  // để vài điểm nhiễu xa không chi phối điểm số
constexpr int kSmoothPixels = 15;
constexpr int kCutPixels = 9;  // phần thiếu nhìn thấy được ít nhiễu hơn nên dùng cửa sổ nhỏ
constexpr int kSplatRadius = 2;  // lấp khe giữa các điểm mẫu (0,5 mm ~ 3 pixel)

// Giới hạn đầu vào, chọn trên 322 mẫu tốt của train + validation.
constexpr double kMinValidShare = 0.5;    // mẫu tốt: ≥ 0,98
constexpr double kMinObjectHeight = 4.0;  // mặt khay gợn tới 2,9 mm
constexpr std::size_t kMinObjectPixels = 50;  // cụm nhỏ hơn là điểm bay
constexpr int kSurfacePixels = 25;  // khoảng 1 mm²: vài pixel lẻ không đủ để nghi ngờ
constexpr double kSureMark = 0.9;  // xác suất; dưới mức này là các mạng chưa cùng ý
constexpr double kMaxScaleError = 0.1;  // các cửa sổ làm mượt tính theo pixel

// Nhiều vật trong một khung. Cỡ là số ô 0,5 mm so với mẫu tham chiếu; mẫu tốt nằm trong
// 0,89–1,17, hai vật dính nhau khoảng 2.
constexpr double kMinPartSize = 0.5, kMaxPartSize = 1.3;
constexpr double kPartMargin = 5.0;  // mm quanh vật được xét khi tìm chỗ mất điểm
// mm quanh vật được dùng khi đo. Hẹp hơn thì không đủ mặt khay để quy đổi mm → pixel như
// lúc đo ảnh một vật: 5 mm làm điểm đổi tới 0,07 mm, 25 mm chỉ còn 0,011 mm.
constexpr double kViewMargin = 25.0;
constexpr int kTileMargin = 8;  // pixel; mạng cần thấy một chút khay quanh vật
constexpr int kNeighbourEdge = 11;  // pixel; mép vật bên cạnh thấy trên ảnh màu nhưng mất điểm đo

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

struct Patch {
    cv::Rect box;
    cv::Point center;
    int area;
};

// Các mảng không có điểm nào. Bỏ các đốm hẹp hơn 3 pixel, nếu không khay lấm tấm sẽ nối
// thành một mảng lớn.
std::vector<Patch> lost_patches(const cv::Mat1b& valid) {
    cv::Mat1b lost;
    cv::morphologyEx(valid == 0, lost, cv::MORPH_OPEN, cv::Mat1b::ones(3, 3));
    cv::Mat1i labels, stats;
    cv::Mat1d centers;
    const int count = cv::connectedComponentsWithStats(lost, labels, stats, centers, 8);
    std::vector<Patch> patches;
    for (int i = 1; i < count; ++i) {
        patches.push_back({{stats(i, cv::CC_STAT_LEFT), stats(i, cv::CC_STAT_TOP),
                            stats(i, cv::CC_STAT_WIDTH), stats(i, cv::CC_STAT_HEIGHT)},
                           {cvRound(centers(i, 0)), cvRound(centers(i, 1))},
                           stats(i, cv::CC_STAT_AREA)});
    }
    return patches;
}

// Từ pixel đầu tới pixel cuối của vật trên mỗi hàng, kể cả chỗ mất điểm ở giữa.
cv::Mat1b part_region(const cv::Mat1b& mask) {
    cv::Mat1b region(mask.size(), uchar{0});
    for (int row = 0; row < mask.rows; ++row) {
        int first = 0, last = mask.cols - 1;
        while (first < mask.cols && !mask(row, first)) ++first;
        while (last > first && !mask(row, last)) --last;
        if (first <= last) region.row(row).colRange(first, last + 1) = 255;
    }
    return region;
}

// Phần điểm bị mất so với vật: mất rải rác giữa các pixel của vật trên cùng một
// hàng, hoặc mảng trống lớn nhất trong ảnh (có thể che một đầu vật hay vật lạ).
double missing_share(const cv::Mat1b& mask, const cv::Mat1b& valid) {
    const cv::Mat1b region = part_region(mask);
    const int span = cv::countNonZero(region), holes = cv::countNonZero(region & (valid == 0));
    int largest = 0;
    for (const Patch& patch : lost_patches(valid)) largest = std::max(largest, patch.area);
    return std::max(double(holes) / span, double(largest) / cv::countNonZero(mask));
}

bool touches_border(const cv::Mat1b& mask) {
    return cv::countNonZero(mask.row(0)) || cv::countNonZero(mask.row(mask.rows - 1)) ||
           cv::countNonZero(mask.col(0)) || cv::countNonZero(mask.col(mask.cols - 1));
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
    if (touches_border(mask)) return "part_out_of_view";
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
    const std::vector<double> squared = target.nearest(source, kMaxDistance).squared;
    return Eigen::Map<const Eigen::VectorXd>(squared.data(), source.cols())
        .cwiseSqrt()
        .cwiseMin(kMaxDistance);
}

struct Fit {
    const Template* reference;
    // std::stable_sort cấp vùng nhớ tạm không theo độ căn lề mà Eigen cần khi có AVX.
    Eigen::Matrix<double, 4, 4, Eigen::DontAlign> pose;
    double error;
};
static_assert(alignof(Fit) <= alignof(std::max_align_t));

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
            const Eigen::Matrix4d pose = icp(coarse, reference.coarse_table, kCoarseRadius, initial);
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
    const Points sparse =
        downsample(part, kFineVoxel)(Eigen::all, Eigen::seq(0, Eigen::last, kAlignEvery));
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
        const Eigen::Matrix4d pose =
            icp(sparse, fits[i].reference->fine_table, kFineRadius, fits[i].pose);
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

// Khoảng cách trung vị giữa hai pixel kề nhau trên mặt nền; NaN nếu không có cặp nào.
double pixel_mm(const Scene& scene) {
    std::vector<double> steps;
    for (std::size_t i = 1; i < scene.pixels.size(); ++i) {
        if (scene.pixels[i] - scene.pixels[i - 1] == cv::Point(1, 0)) {
            steps.push_back((scene.points.col(i) - scene.points.col(i - 1)).head<2>().norm());
        }
    }
    if (steps.empty()) return std::numeric_limits<double>::quiet_NaN();
    return quantile(std::move(steps), 0.5);
}

// Trung vị của một con số trên các mẫu tham chiếu.
template <typename Value>
double typical(const Model& model, Value value) {
    std::vector<double> values;
    for (const Template& item : model.templates) values.push_back(value(item));
    return quantile(std::move(values), 0.5);
}

Inspection unmeasurable(std::string reason) {
    return {Verdict::UNMEASURABLE, std::move(reason), {}, {}, {}};
}

// Lý do cả ảnh không đo được, bất kể trong ảnh có gì; rỗng nếu bình thường.
std::string image_problem(const Scene& scene, const Model& model) {
    if (scene.pixels.empty() ||
        double(scene.pixels.size()) < kMinValidShare * double(scene.valid.total())) {
        return "missing_points";
    }
    const double expected = typical(model, [](const Template& item) { return item.pixel_mm; });
    const bool same_scale = std::abs(pixel_mm(scene) / expected - 1) <= kMaxScaleError;
    return same_scale ? "" : "wrong_scale";  // NaN cũng rơi vào đây
}

// Đo vật là cụm đầu tiên của cảnh và so với hai ngưỡng.
Inspection measure(const Scene& scene, const Model& model) {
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

// Độ xám trung vị của vật, để nhận ra đèn tắt hoặc ảnh cháy sáng.
double brightness(const cv::Mat3b& bgr, const cv::Mat1b& mask) {
    cv::Mat1b grey;
    cv::cvtColor(bgr, grey, cv::COLOR_BGR2GRAY);
    std::vector<double> values;
    for (int row = 0; row < mask.rows; ++row) {
        for (int col = 0; col < mask.cols; ++col) {
            if (mask(row, col)) values.push_back(grey(row, col));
        }
    }
    return quantile(std::move(values), 0.5);
}

bool colour_is_usable(const cv::Mat3b& bgr, const cv::Mat1b& mask, const Appearance& appearance) {
    const double level = brightness(bgr, mask);
    return level >= appearance.brightness_min && level <= appearance.brightness_max;
}

// Điểm bề mặt: trung bình của các pixel đáng ngờ nhất trong vùng vật.
double surface_score(const cv::Mat1f& probability, const cv::Mat1b& region) {
    std::vector<float> values(kSurfacePixels, 0.0f);  // vùng nhỏ hơn vẫn chia cho chừng này
    for (int row = 0; row < region.rows; ++row) {
        for (int col = 0; col < region.cols; ++col) {
            if (region(row, col)) values.push_back(probability(row, col));
        }
    }
    const auto end = values.begin() + kSurfacePixels;
    std::nth_element(values.begin(), end - 1, values.end(), std::greater<>());
    return std::accumulate(values.begin(), end, 0.0) / kSurfacePixels;
}

// Cho mạng xem một vật và ghi thêm vào kết quả đo hình dạng của nó. Ba ảnh cùng cỡ, `corner`
// là vị trí của chúng trong khung hình.
void look_at_surface(Inspection& result, const Appearance& appearance, const cv::Mat3b& bgr,
                     const cv::Mat1d& heat, const cv::Mat1b& region, cv::Point corner,
                     double pixel_mm) {
    const cv::Mat1f seen = appearance.network.probability(bgr, heat);
    result.appearance = surface_score(seen, region);
    if (*result.appearance <= appearance.review) return;
    cv::Mat1d inside;
    seen.convertTo(inside, CV_64F);
    inside.setTo(0.0, region == 0);
    // Pixel cao nhất không thấp hơn trung bình, nên luôn có ít nhất một vùng để chỉ cho người xem.
    const auto marks = find_defects(inside, appearance.review, pixel_mm, DefectKind::Appearance);
    for (Defect mark : marks) {
        // Xếp chắc nhất trước. Đã có chỗ gần như chắc chắn thì các chỗ vừa quá ngưỡng chỉ làm rối mắt;
        // chúng không đổi kết luận, vì kết luận lấy từ điểm của cả vật.
        if (marks.front().peak >= kSureMark && mark.peak < kSureMark) break;
        mark.row += corner.y;
        mark.col += corner.x;
        result.defects.push_back(mark);
    }
    if (result.verdict == Verdict::OK) {
        result.verdict = Verdict::REVIEW;
        result.reason = "appearance";
    }
}

// Ô cỡ `size`, có vật ở giữa. Ô được dời vào trong khung nếu khung đủ lớn, nên ảnh một
// vật chụp đúng cỡ lúc học được giữ nguyên.
cv::Rect tile_around(const cv::Rect& part, cv::Size size, cv::Size frame) {
    const auto start = [](int middle, int length, int total) {
        const int spare = total - length;
        return std::clamp(middle - length / 2, std::min(spare, 0), std::max(spare, 0));
    };
    return {start(part.x + part.width / 2, size.width, frame.width),
            start(part.y + part.height / 2, size.height, frame.height), size.width, size.height};
}

// Phần khung hình đưa cho mạng. Phần lớn ảnh lúc học là khay trống, bỏ đi thì mạng chạy nhanh hơn.
// Ngưỡng của mạng phụ thuộc vào ô này: phải giống network_tile trong src/visionqc/inspection.py.
cv::Rect network_tile(const cv::Rect& part, const Appearance& appearance, cv::Size frame) {
    const bool fits = std::max(part.width, part.height) + 2 * kTileMargin <= appearance.tile;
    const cv::Size size = fits ? cv::Size(appearance.tile, appearance.tile) : appearance.image_size;
    return tile_around(part, size, frame);
}

template <typename Pixel>
cv::Mat_<Pixel> crop(const cv::Mat_<Pixel>& image, const cv::Rect& box, const Pixel& outside) {
    cv::Mat_<Pixel> out(box.size(), outside);
    const cv::Rect shared = box & cv::Rect({0, 0}, image.size());
    image(shared).copyTo(out(shared - box.tl()));
    return out;
}

// Màu trung vị của khay, tức là các pixel không thuộc vật nào.
cv::Vec3b tray_colour(const cv::Mat3b& bgr, const cv::Mat1i& owner) {
    std::vector<uchar> values[3];
    for (int row = 0; row < bgr.rows; ++row) {
        for (int col = 0; col < bgr.cols; ++col) {
            if (owner(row, col) >= 0) continue;
            for (int c = 0; c < 3; ++c) values[c].push_back(bgr(row, col)[c]);
        }
    }
    cv::Vec3b colour;
    for (int c = 0; c < 3; ++c) {
        const auto middle = values[c].begin() + values[c].size() / 2;
        std::nth_element(values[c].begin(), middle, values[c].end());
        colour[c] = *middle;
    }
    return colour;
}

// Ảnh màu của riêng một vật: các vật khác bị tô màu khay, vì mạng chỉ học ảnh có một vật.
cv::Mat3b picture_of_part(const cv::Mat3b& bgr, const cv::Mat1i& owner, int part,
                          const cv::Mat1b& region, const cv::Rect& tile, const cv::Vec3b& tray) {
    const cv::Mat1i who = crop(owner, tile, -1);
    double last = 0;
    cv::minMaxLoc(who, nullptr, &last);
    cv::Mat1b hidden(tile.size(), uchar{0});
    for (int other = 0; other <= int(last); ++other) {
        if (other != part) hidden |= part_region(who == other);
    }
    cv::dilate(hidden, hidden, cv::Mat1b::ones(kNeighbourEdge, kNeighbourEdge));
    cv::Mat3b out = crop(bgr, tile, tray);
    out.setTo(cv::Scalar(tray), hidden & (region == 0));
    return out;
}

// Cảnh chỉ gồm các điểm trong hộp, bỏ điểm của vật khác; `part` thành cụm duy nhất.
// `owner` là số thứ tự vật tại từng pixel, −1 nếu không thuộc vật nào.
Scene cut_out(const Scene& scene, const cv::Mat1i& owner, int part, const cv::Rect& box) {
    std::vector<int> kept;
    Scene out;
    out.valid = cv::Mat1b(box.size(), uchar{0});
    out.clusters.resize(1);
    for (std::size_t i = 0; i < scene.pixels.size(); ++i) {
        const cv::Point pixel = scene.pixels[i];
        if (!box.contains(pixel) || (owner(pixel) >= 0 && owner(pixel) != part)) continue;
        if (owner(pixel) == part) out.clusters[0].push_back(int(kept.size()));
        kept.push_back(int(i));
        out.pixels.push_back(pixel - box.tl());
        out.valid(pixel - box.tl()) = 255;
    }
    out.points = select(scene.points, kept);
    return out;
}

// Đo một vật của khung hình; bản đồ và vị trí lỗi trả về theo pixel của cả khung.
Inspection inspect_part(const Scene& scene, const Model& model, const cv::Mat1i& owner,
                        int part, const std::vector<int>& cluster, const cv::Rect& box,
                        const cv::Rect& view, const cv::Mat3b& bgr, const cv::Vec3b& tray) {
    const cv::Mat1b mask = scene.mask(cluster);
    if (touches_border(mask)) return unmeasurable("part_out_of_view");
    const Points points = select(scene.points, cluster);
    const Points fine = downsample(transform(canonical_pose(points), points), kFineVoxel);
    const double size =
        double(fine.cols()) /
        typical(model, [](const Template& item) { return double(item.fine.points().cols()); });
    if (size < kMinPartSize) return unmeasurable("extra_object");
    if (size > kMaxPartSize) return unmeasurable("parts_touching");

    // Pixel của vật bên cạnh có điểm đo, nên không phải là chỗ mất điểm.
    if (missing_share(owner(box) == part, scene.valid(box)) > model.limits.max_missing_share) {
        return unmeasurable("missing_points");
    }
    cv::Rect tile;
    if (model.appearance) {
        const cv::Rect tight = cv::boundingRect(mask);
        tile = network_tile(tight, *model.appearance, bgr.size());
        // Phần vật nằm ngoài ô thì mạng không nhìn thấy, nên không được báo OK.
        if ((tile & tight) != tight) return unmeasurable("part_out_of_view");
        if (!colour_is_usable(bgr, mask, *model.appearance)) return unmeasurable("bad_colour_image");
    }
    Inspection result = measure(cut_out(scene, owner, part, view), model);
    for (Defect& defect : result.defects) {
        defect.row += view.y;
        defect.col += view.x;
    }
    cv::Mat1d heat = cv::Mat1d::zeros(scene.valid.size());
    result.heat.copyTo(heat(view));
    result.heat = heat;
    if (model.appearance) {
        const cv::Mat1b region = crop(part_region(mask), tile, uchar{0});
        look_at_surface(result, *model.appearance,
                        picture_of_part(bgr, owner, part, region, tile, tray),
                        crop(heat, tile, 0.0), region, tile.tl(), pixel_mm(scene));
    }
    return result;
}

// Có mạng thì phải có ảnh màu và ngược lại: đoán thay người dùng ở đây sẽ thành báo OK nhầm.
void check_colour_image(const cv::Mat3f& xyz_m, const Model& model, const cv::Mat3b& bgr) {
    if (model.appearance && bgr.empty()) {
        throw std::invalid_argument("Mô hình có mạng nhìn bề mặt nên cần ảnh màu");
    }
    if (!model.appearance && !bgr.empty()) {
        throw std::invalid_argument("Có ảnh màu nhưng mô hình không có mạng nhìn bề mặt");
    }
    if (!bgr.empty() && bgr.size() != xyz_m.size()) {
        throw std::invalid_argument("Ảnh màu và ảnh XYZ khác cỡ");
    }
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

Template build_template(Points fine, Points coarse, double pixel_mm) {
    const NearestNeighbor fine_tree(std::move(fine)), coarse_tree(std::move(coarse));
    return {fine_tree, coarse_tree, pixel_mm, NearestTable(fine_tree, kFineCell, kFineRadius),
            NearestTable(coarse_tree, kCoarseCell, kCoarseRadius)};
}

Template make_template(const cv::Mat3f& xyz_m, const Limits& limits) {
    const Scene scene = read_scene(xyz_m, limits);
    // Mẫu tham chiếu hỏng sẽ khiến sản phẩm hỏng giống nó được báo OK.
    if (const std::string problem = input_problem(scene, limits); !problem.empty()) {
        throw std::invalid_argument("Không dùng làm mẫu tham chiếu được: " + problem);
    }
    Points part = select(scene.points, scene.clusters.front());
    part = transform(canonical_pose(part), part);
    return build_template(downsample(part, kFineVoxel), downsample(part, kCoarseVoxel),
                          pixel_mm(scene));
}

std::vector<Defect> find_defects(const cv::Mat1d& heat, double threshold, double pixel_mm,
                                 DefectKind kind) {
    cv::Mat1i labels;
    cv::Mat stats, centers;
    const int count =
        cv::connectedComponentsWithStats(heat > threshold, labels, stats, centers, 8);
    std::vector<Defect> defects(count - 1, Defect{0, 0, -1.0, 0.0, kind});
    for (int row = 0; row < heat.rows; ++row) {
        for (int col = 0; col < heat.cols; ++col) {
            if (labels(row, col) == 0) continue;
            Defect& defect = defects[labels(row, col) - 1];
            if (heat(row, col) > defect.peak) {
                defect.row = row;
                defect.col = col;
                defect.peak = heat(row, col);
            }
        }
    }
    for (int i = 1; i < count; ++i) {
        defects[i - 1].size_mm =
            2.0 * std::sqrt(stats.at<int>(i, cv::CC_STAT_AREA) / CV_PI) * pixel_mm;
    }
    std::stable_sort(defects.begin(), defects.end(),
                     [](const Defect& a, const Defect& b) { return a.peak > b.peak; });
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
    if (model.appearance) check_appearance(*model.appearance);
}

void check_appearance(const Appearance& appearance) {
    if (!(appearance.review > 0 && appearance.review < 1)) {
        throw std::invalid_argument("Ngưỡng của mạng phải nằm giữa 0 và 1");
    }
    if (!(appearance.brightness_min >= 0 && appearance.brightness_max > appearance.brightness_min)) {
        throw std::invalid_argument("Khoảng độ sáng của ảnh màu không hợp lệ");
    }
    if (appearance.image_size.width <= 0 || appearance.image_size.height <= 0) {
        throw std::invalid_argument("Thiếu cỡ ảnh lúc mạng học");
    }
    if (appearance.tile <= 0 ||
        appearance.tile > std::min(appearance.image_size.width, appearance.image_size.height)) {
        throw std::invalid_argument("Ô cho mạng nhìn phải lớn hơn 0 và không lớn hơn ảnh lúc học");
    }
}

Inspection inspect(const cv::Mat3f& xyz_m, const Model& model, const cv::Mat3b& bgr) {
    check_model(model);
    check_colour_image(xyz_m, model, bgr);
    // Khác cỡ thì một pixel không còn ứng với cùng số mm như lúc mạng học.
    if (model.appearance && bgr.size() != model.appearance->image_size) {
        throw std::invalid_argument("Ảnh màu khác cỡ lúc mạng học");
    }
    const Scene scene = read_scene(xyz_m, model.limits);
    if (std::string problem = image_problem(scene, model); !problem.empty()) {
        return unmeasurable(std::move(problem));
    }
    if (std::string problem = input_problem(scene, model.limits); !problem.empty()) {
        return unmeasurable(std::move(problem));
    }
    if (!model.appearance) return measure(scene, model);
    const cv::Mat1b mask = scene.mask(scene.clusters.front());
    if (!colour_is_usable(bgr, mask, *model.appearance)) return unmeasurable("bad_colour_image");
    Inspection result = measure(scene, model);
    const cv::Mat3b clean = repair_dead_pixels(bgr);
    // Ảnh đúng cỡ lúc học nên ô luôn nằm trọn trong ảnh.
    const cv::Rect tile = network_tile(cv::boundingRect(mask), *model.appearance, bgr.size());
    look_at_surface(result, *model.appearance, clean(tile), result.heat(tile),
                    part_region(mask)(tile), tile.tl(), pixel_mm(scene));
    return result;
}

std::vector<PartResult> inspect_frame(const cv::Mat3f& xyz_m, const Model& model,
                                      const cv::Mat3b& bgr) {
    check_model(model);
    check_colour_image(xyz_m, model, bgr);
    const Scene scene = read_scene(xyz_m, model.limits);
    if (std::string problem = image_problem(scene, model); !problem.empty()) {
        return {{xyz_m.rows / 2, xyz_m.cols / 2, unmeasurable(std::move(problem))}};
    }
    std::vector<const std::vector<int>*> objects;
    for (const auto& cluster : scene.clusters) {
        if (is_object(scene, cluster)) objects.push_back(&cluster);
    }
    if (objects.empty()) return {};

    cv::Mat1i owner(scene.valid.size(), -1);
    const cv::Rect frame({0, 0}, scene.valid.size());
    const auto grow = [&, step = pixel_mm(scene)](cv::Rect box, double mm) {
        const int margin = int(std::ceil(mm / step));
        return (box - cv::Point(margin, margin) + cv::Size(2 * margin, 2 * margin)) & frame;
    };
    std::vector<cv::Rect> boxes, views;
    std::vector<cv::Point> centers;
    std::vector<double> areas;
    for (std::size_t i = 0; i < objects.size(); ++i) {
        std::vector<cv::Point> pixels;
        cv::Point2d sum;
        for (const int point : *objects[i]) {
            pixels.push_back(scene.pixels[point]);
            sum += cv::Point2d(pixels.back());
            owner(pixels.back()) = int(i);
        }
        const cv::Rect tight = cv::boundingRect(pixels);
        boxes.push_back(grow(tight, kPartMargin));
        views.push_back(grow(tight, kViewMargin));
        centers.emplace_back(sum / double(pixels.size()));
        areas.push_back(double(pixels.size()));
    }
    const cv::Mat3b clean = model.appearance ? repair_dead_pixels(bgr) : bgr;
    const cv::Vec3b tray = model.appearance ? tray_colour(clean, owner) : cv::Vec3b();
    std::vector<PartResult> results;
    for (std::size_t i = 0; i < objects.size(); ++i) {
        results.push_back({centers[i].y, centers[i].x,
                           inspect_part(scene, model, owner, int(i), *objects[i], boxes[i],
                                        views[i], clean, tray)});
    }
    // Mảng mất điểm nằm ngoài mọi hộp mà đủ lớn thì có thể đang che cả một vật.
    const double large = model.limits.max_missing_share * quantile(areas, 0.5);
    for (const Patch& patch : lost_patches(scene.valid)) {
        const bool beside_a_part = std::any_of(boxes.begin(), boxes.end(), [&](const auto& box) {
            return (box & patch.box).area() > 0;
        });
        if (!beside_a_part && patch.area > large) {
            results.push_back({patch.center.y, patch.center.x, unmeasurable("missing_points")});
        }
    }
    std::stable_sort(results.begin(), results.end(), [](const auto& a, const auto& b) {
        return std::pair(a.col, a.row) < std::pair(b.col, b.row);
    });
    return results;
}

}  // namespace visionqc
