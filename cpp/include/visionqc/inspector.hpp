// Kiểm tra một sản phẩm: OK, NG hoặc không đo được.
// Chỉ báo OK khi phép đo đáng tin; đầu vào bất thường là UNMEASURABLE kèm lý do.
// Các quy tắc phải khớp với src/visionqc/baseline3d.py và inspection.py.
#pragma once

#include "visionqc/geometry.hpp"

#include <optional>
#include <string>
#include <vector>

namespace visionqc {

// Đám mây điểm kèm kd-tree dựng sẵn.
struct Surface {
    explicit Surface(Points cloud) : points(std::move(cloud)), tree(points) {}

    Points points;
    NearestNeighbor tree;
};

// Một mẫu tốt trong hệ tọa độ chuẩn, ở hai mật độ điểm.
struct Template {
    Surface fine, coarse;
};

struct Model {
    std::vector<Template> templates;
    int nearest = 7;  // số mẫu giống nhất được khớp tinh
    std::optional<double> threshold_mm;
};

enum class Verdict { OK, NG, UNMEASURABLE };
const char* to_string(Verdict verdict);

// Một vùng sai lệch vượt ngưỡng; size_mm là đường kính tương đương.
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

Template make_template(const cv::Mat3f& xyz_m);

std::vector<Defect> find_defects(const cv::Mat1d& heat, double threshold, double pixel_mm);

// Ném std::invalid_argument nếu mô hình thiếu mẫu hoặc thiếu ngưỡng hợp lệ.
Inspection inspect(const cv::Mat3f& xyz_m, const Model& model);

}  // namespace visionqc
