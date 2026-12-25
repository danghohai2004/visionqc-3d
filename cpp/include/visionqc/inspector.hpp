// Kiểm tra một sản phẩm: OK, cần người xem, NG hoặc không đo được.
// Chỉ báo OK khi phép đo đáng tin; đầu vào bất thường là UNMEASURABLE kèm lý do.
// Các quy tắc phải khớp với src/visionqc/baseline3d.py và inspection.py.
#pragma once

#include "visionqc/geometry.hpp"
#include "visionqc/surface.hpp"

#include <optional>
#include <string>
#include <vector>

namespace visionqc {

// Một mẫu tốt trong hệ tọa độ chuẩn, ở hai mật độ điểm.
struct Template {
    NearestNeighbor fine, coarse;
    double pixel_mm;  // khoảng cách giữa hai pixel kề nhau trong ảnh đã chụp mẫu
    NearestTable fine_table, coarse_table;  // chỉ để khớp hình; phép đo cuối tìm chính xác
};

Template build_template(Points fine, Points coarse, double pixel_mm);

// Phần nhìn ảnh màu. Mạng chỉ được nhờ người xem, không bao giờ tự loại hàng.
struct Appearance {
    SurfaceNetwork network;
    double review;  // điểm bề mặt cao hơn mức này: người xem lại
    double brightness_min, brightness_max;  // độ xám trung vị của vật; ngoài khoảng là ảnh hỏng
    cv::Size image_size;                    // cỡ ảnh lúc học
    int tile;  // pixel; mạng chỉ nhìn ô vuông cạnh này quanh vật, hoặc cả image_size nếu vật không vừa
};

struct Model {
    std::vector<Template> templates;
    int nearest = 20;  // số mẫu giống nhất được khớp tinh, như bản Python
    std::optional<double> threshold_mm;  // lệch hơn mức này là NG
    Limits limits;
    std::optional<double> review_mm;  // từ mức này tới threshold_mm: người xem lại
    std::optional<Appearance> appearance = {};  // có thì mọi lần kiểm tra phải kèm ảnh màu
};

// Giá trị cũng là mã thoát của chương trình.
enum class Verdict { OK, REVIEW, NG, UNMEASURABLE };
const char* to_string(Verdict verdict);

enum class DefectKind { Shape, Appearance };

// Một vùng vượt ngưỡng xem (hoặc ngưỡng NG, nếu mô hình không có ngưỡng xem).
struct Defect {
    int row, col;
    double peak;     // Shape: sai lệch (mm); Appearance: xác suất lỗi (0–1)
    double size_mm;  // đường kính tương đương
    DefectKind kind = DefectKind::Shape;
};

struct Inspection {
    Verdict verdict;
    std::string reason;
    std::optional<double> score_mm;
    std::vector<Defect> defects;  // Shape trước, rồi Appearance; mỗi loại nặng nhất trước
    cv::Mat1d heat;               // bản đồ sai lệch (mm), rỗng nếu không đo được
    std::optional<double> appearance = {};  // điểm bề mặt, nếu mô hình có mạng
};

Template make_template(const cv::Mat3f& xyz_m, const Limits& limits = {});

std::vector<Defect> find_defects(const cv::Mat1d& heat, double threshold, double pixel_mm,
                                 DefectKind kind = DefectKind::Shape);

// Ném std::invalid_argument nếu mô hình thiếu mẫu, thiếu ngưỡng hoặc ngưỡng không hợp lệ.
void check_model(const Model& model);
void check_appearance(const Appearance& appearance);

// Gọi check_model trước khi đo. `bgr` là ảnh màu chụp cùng lúc, cùng cỡ ảnh XYZ; ném
// std::invalid_argument nếu mô hình cần mà thiếu, không cần mà có, hoặc sai cỡ.
Inspection inspect(const cv::Mat3f& xyz_m, const Model& model, const cv::Mat3b& bgr = {});

// Kết quả của một vật trong khung hình; row, col là tâm vật theo pixel của cả khung.
struct PartResult {
    int row, col;
    Inspection inspection;
};

// Kiểm tra khung hình có nhiều sản phẩm cùng loại nằm rời nhau, mỗi vật một kết luận,
// xếp từ trái sang phải; rỗng nghĩa là không có vật nào. Hai vật dính hoặc đè nhau là
// "parts_touching". Khung không đo được thì trả về một kết quả ở giữa khung.
std::vector<PartResult> inspect_frame(const cv::Mat3f& xyz_m, const Model& model,
                                      const cv::Mat3b& bgr = {});

}  // namespace visionqc
