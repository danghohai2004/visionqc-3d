#include "visionqc/model.hpp"

#include <opencv2/imgcodecs.hpp>
#include <opencv2/imgproc.hpp>

#include <exception>
#include <optional>
#include <stdexcept>

namespace visionqc {
namespace {

// Tăng khi cách tính điểm hoặc cách kết luận đổi: ngưỡng chỉ đúng với cách đã tạo ra nó.
constexpr int kMethod = 4;

// Eigen 3×N theo cột trùng bố cục bộ nhớ với cv::Mat N×3 theo hàng.
cv::Mat to_mat(const Points& points) {
    return cv::Mat(int(points.cols()), 3, CV_64F, const_cast<double*>(points.data())).clone();
}

Points to_points(const cv::FileNode& node) {
    cv::Mat mat;
    node >> mat;
    if (mat.empty() || mat.type() != CV_64FC1 || mat.cols != 3 || !cv::checkRange(mat)) {
        throw std::runtime_error("đám mây điểm không hợp lệ");
    }
    return Eigen::Map<const Points>(mat.ptr<double>(), 3, mat.rows);
}

// Nội dung file ONNX dưới dạng số 32 bit: đọc lại nhanh gấp ba so với từng byte một.
cv::Mat pack(std::vector<uchar> bytes) {
    bytes.resize((bytes.size() + 3) / 4 * 4);
    return cv::Mat(1, int(bytes.size() / 4), CV_32S, bytes.data()).clone();
}

std::vector<uchar> unpack(const cv::Mat& packed, int size) {
    if (packed.type() != CV_32SC1 || packed.rows != 1 || size <= 0 || (size + 3) / 4 != packed.cols) {
        throw std::runtime_error("mạng không trọn vẹn");
    }
    return {packed.ptr<uchar>(), packed.ptr<uchar>() + size};
}

Appearance read_appearance(const cv::FileNode& node) {
    for (const char* name : {"network", "network_bytes", "review", "brightness_min",
                             "brightness_max", "width", "height", "tile"}) {
        if (node[name].empty()) {
            throw std::runtime_error(std::string("mạng nhìn bề mặt thiếu ") + name);
        }
    }
    cv::Mat onnx;
    node["network"] >> onnx;
    return {SurfaceNetwork(unpack(onnx, int(node["network_bytes"]))),
            double(node["review"]),
            double(node["brightness_min"]),
            double(node["brightness_max"]),
            {int(node["width"]), int(node["height"])},
            int(node["tile"])};
}

Model read_model(const cv::FileStorage& file) {
    // Khóa cuối cùng: thiếu nó nghĩa là file bị cắt cụt.
    if (!file.isOpened() || int(file["complete"]) != 1) {
        throw std::runtime_error("không phải file mô hình hoặc file không trọn vẹn");
    }
    if (int(file["method"]) != kMethod) {
        throw std::runtime_error("mô hình thuộc cách đo khác; hãy tạo lại mô hình");
    }
    if (file["cluster_radius_mm"].empty() || file["max_missing_share"].empty() ||
        file["min_height_mm"].empty()) {
        throw std::runtime_error("thiếu giới hạn đầu vào; hãy tạo lại mô hình");
    }
    Model model;
    model.nearest = int(file["nearest"]);
    model.limits = {double(file["cluster_radius_mm"]), double(file["max_missing_share"]),
                    double(file["min_height_mm"])};
    if (!file["threshold_mm"].empty()) model.threshold_mm = double(file["threshold_mm"]);
    if (!file["review_mm"].empty()) model.review_mm = double(file["review_mm"]);
    if (!file["appearance"].empty()) model.appearance = read_appearance(file["appearance"]);
    struct Reference {
        Points fine, coarse;
        double pixel_mm;
    };
    std::vector<Reference> references;
    for (const cv::FileNode& node : file["templates"]) {
        const double pixel_mm = node["pixel_mm"].empty() ? 0 : double(node["pixel_mm"]);
        if (!(pixel_mm > 0)) {
            throw std::runtime_error("mẫu tham chiếu thiếu cỡ pixel; hãy tạo lại mô hình");
        }
        references.push_back({to_points(node["fine"]), to_points(node["coarse"]), pixel_mm});
    }
    if (references.empty()) throw std::runtime_error("không có mẫu tham chiếu");
    // Bảng tra không nằm trong file để file không lớn thêm.
    std::vector<std::optional<Template>> built(references.size());
    std::exception_ptr failure;  // ngoại lệ không được thoát ra khỏi vùng song song
#pragma omp parallel for schedule(dynamic)
    for (std::size_t i = 0; i < built.size(); ++i) {
        try {
            Reference& item = references[i];
            built[i] = build_template(std::move(item.fine), std::move(item.coarse), item.pixel_mm);
        } catch (...) {
#pragma omp critical
            failure = std::current_exception();
        }
    }
    if (failure) std::rethrow_exception(failure);
    for (auto& item : built) model.templates.push_back(std::move(*item));
    return model;
}

cv::Mat read_image(const std::string& path) {
    cv::Mat image;
    try {
        image = cv::imread(path, cv::IMREAD_UNCHANGED);
    } catch (const cv::Exception& error) {
        throw std::runtime_error("Không đọc được ảnh " + path + ": " + error.what());
    }
    if (image.empty()) throw std::runtime_error("Không đọc được ảnh " + path);
    return image;
}

}  // namespace

cv::Mat3f load_xyz(const std::string& path) {
    const cv::Mat image = read_image(path);
    if (image.type() != CV_32FC3) {
        throw std::runtime_error("Ảnh XYZ phải là float32 ba kênh: " + path);
    }
    cv::Mat3f xyz;
    cv::cvtColor(image, xyz, cv::COLOR_BGR2RGB);  // imread trả về Z, Y, X
    return xyz;
}

cv::Mat3b load_rgb(const std::string& path) {
    const cv::Mat image = read_image(path);
    cv::Mat3b bgr;
    if (image.type() == CV_8UC3) {
        bgr = image;
    } else if (image.type() == CV_8UC4) {
        cv::cvtColor(image, bgr, cv::COLOR_BGRA2BGR);
    } else {
        throw std::runtime_error("Ảnh màu phải là 8 bit, ba hoặc bốn kênh: " + path);
    }
    return bgr;
}

void save_model(const std::string& path, const Model& model) {
    try {
        cv::FileStorage file(path, cv::FileStorage::WRITE | cv::FileStorage::BASE64);
        if (!file.isOpened()) throw std::runtime_error("không mở được để ghi");
        file << "method" << kMethod;
        file << "nearest" << model.nearest;
        if (model.threshold_mm) file << "threshold_mm" << *model.threshold_mm;
        if (model.review_mm) file << "review_mm" << *model.review_mm;
        file << "cluster_radius_mm" << model.limits.cluster_radius_mm;
        file << "max_missing_share" << model.limits.max_missing_share;
        file << "min_height_mm" << model.limits.min_height_mm;
        if (model.appearance) {
            const Appearance& item = *model.appearance;
            file << "appearance" << "{" << "review" << item.review << "brightness_min"
                 << item.brightness_min << "brightness_max" << item.brightness_max << "width"
                 << item.image_size.width << "height" << item.image_size.height << "tile" << item.tile
                 << "network_bytes" << int(item.network.onnx().size()) << "network"
                 << pack(item.network.onnx()) << "}";
        }
        file << "templates" << "[";
        for (const Template& item : model.templates) {
            file << "{" << "pixel_mm" << item.pixel_mm << "fine" << to_mat(item.fine.points()) << "coarse"
                 << to_mat(item.coarse.points()) << "}";
        }
        file << "]" << "complete" << 1;
    } catch (const std::exception& error) {
        throw std::runtime_error("Không ghi được mô hình " + path + ": " + error.what());
    }
    load_model(path);  // đọc lại: đĩa đầy không làm FileStorage báo lỗi
}

Model load_model(const std::string& path) {
    try {
        return read_model(cv::FileStorage(path, cv::FileStorage::READ));
    } catch (const std::exception& error) {
        throw std::runtime_error("Không đọc được mô hình " + path + ": " + error.what());
    }
}

}  // namespace visionqc
