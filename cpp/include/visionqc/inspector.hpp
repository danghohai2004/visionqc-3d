// Kiểm tra một sản phẩm: OK, cần người xem, NG hoặc không đo được.
// Chỉ báo OK khi phép đo đáng tin; đầu vào bất thường là UNMEASURABLE kèm lý do.
// Các quy tắc phải khớp với src/visionqc/baseline3d.py và inspection.py.
#pragma once

#include "visionqc/geometry.hpp"

#include <optional>
#include <string>
#include <vector>

namespace visionqc {

// Một mẫu tốt trong hệ tọa độ chuẩn, ở hai mật độ điểm.
struct Template {
    NearestNeighbor fine, coarse;
};

struct Model {
    std::vector<Template> templates;
    int nearest = 20;  // số mẫu giống nhất được khớp tinh, như bản Python
    std::optional<double> threshold_mm;  // lệch hơn mức này là NG
    Limits limits;
    std::optional<double> review_mm;  // từ mức này tới threshold_mm: người xem lại
};

// Giá trị cũng là mã thoát của chương trình.
enum class Verdict { OK, REVIEW, NG, UNMEASURABLE };
const char* to_string(Verdict verdict);

// Một vùng sai lệch vượt ngưỡng xem (hoặc ngưỡng NG, nếu mô hình không có ngưỡng xem);
// size_mm là đường kính tương đương.
struct Defect {
    int row, col;
    double peak_mm, size_mm;
};

struct Inspection {
    Verdict verdict;
    std::string reason;
    std::optional<double> score_mm;
    std::vector<Defect> defects;  // nặng nhất trước
    cv::Mat1d heat;               // bản đồ sai lệch (mm), rỗng nếu không đo được
};

Template make_template(const cv::Mat3f& xyz_m, const Limits& limits = {});

std::vector<Defect> find_defects(const cv::Mat1d& heat, double threshold, double pixel_mm);

// Ném std::invalid_argument nếu mô hình thiếu mẫu, thiếu ngưỡng hoặc ngưỡng không hợp lệ.
void check_model(const Model& model);

// Gọi check_model trước khi đo.
Inspection inspect(const cv::Mat3f& xyz_m, const Model& model);

}  // namespace visionqc
