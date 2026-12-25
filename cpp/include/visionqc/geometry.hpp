// Hình học của bộ kiểm tra: mặt nền, cụm điểm, giảm điểm và khớp ICP.
// Mọi khoảng cách tính bằng mm; ảnh XYZ đầu vào tính bằng mét.
// Các quy tắc phải khớp với src/visionqc/baseline3d.py.
#pragma once

#include <Eigen/Dense>
#include <opencv2/core.hpp>

#include <limits>
#include <memory>
#include <vector>

namespace visionqc {

// Giới hạn đầu vào khác nhau theo sản phẩm, đo trên mẫu tốt của chính nó. Vật cao
// tự che khuất: bóng che tách vật thành nhiều cụm và để lại mảng trống.
struct Limits {
    double cluster_radius_mm = 1.0;   // hai cụm cách nhau dưới mức này là một vật
    double max_missing_share = 0.05;  // phần điểm mất tối đa so với vật
    double min_height_mm = 2.0;       // thấp hơn mức này là gợn của khay
};

using Points = Eigen::Matrix<double, 3, Eigen::Dynamic>;

// Các điểm hợp lệ trong hệ mặt nền (z là chiều cao) và những cụm nhô lên.
struct Scene {
    Points points;
    cv::Mat1b valid;
    std::vector<cv::Point> pixels;            // pixel của từng điểm, theo hàng
    std::vector<std::vector<int>> clusters;  // chỉ số điểm, cụm lớn nhất trước

    cv::Mat1b mask(const std::vector<int>& index) const;
};

// Đám mây điểm kèm kd-tree; sao chép thì dùng chung dữ liệu.
class NearestNeighbor {
public:
    explicit NearestNeighbor(Points points);

    const Points& points() const;

    // Điểm gần nhất của từng điểm hỏi, trong số các điểm gần hơn `limit`. Không có điểm
    // nào thì chỉ số là −1, khoảng cách vô cùng. Đặt `limit` sát mức cần thì nhanh hơn
    // nhiều, vì điểm hỏi nằm xa đám mây tốn công tìm nhất.
    struct Matches {
        std::vector<int> index;
        std::vector<double> squared;  // bình phương khoảng cách
    };
    Matches nearest(const Points& queries,
                    double limit = std::numeric_limits<double>::infinity()) const;
    std::vector<int> within(const Eigen::Vector3d& query, double radius) const;
    // `count` điểm gần nhất quanh mỗi điểm của đám mây, xếp liền nhau; thiếu thì lặp lại nó.
    std::vector<int> beside(int count) const;

private:
    struct Tree;
    std::shared_ptr<const Tree> tree_;
};

// Bảng tra điểm gần nhất, phủ hết vùng cách đám mây tới `reach`. Mỗi ô vuông nhớ điểm gần
// tâm ô nhất; từ đó đi sang điểm kề bên tới khi không còn điểm nào gần hơn. Bỏ bước đi này
// thì trên mặt phẳng đều, mọi điểm nằm sát mép ô bị ghép lệch về cùng một phía, và vật
// trượt đi cả một nấc. Nhanh hơn kd-tree nhiều, nhưng khoảng 1% lần tra không ra đúng điểm
// gần nhất, nên chỉ dùng để khớp hình, không để đo.
class NearestTable {
public:
    // Ném std::invalid_argument nếu đám mây trải quá rộng.
    NearestTable(const NearestNeighbor& cloud, double cell_mm, double reach_mm);

    const Points& points() const { return cloud_.points(); }

    // Như NearestNeighbor::nearest; `limit` không được vượt `reach`.
    NearestNeighbor::Matches nearest(const Points& queries, double limit) const;

private:
    NearestNeighbor cloud_;
    double cell_;
    Eigen::Vector3d origin_;
    Eigen::Array3i size_;
    std::shared_ptr<const std::vector<int>> cells_;  // theo x, rồi y, rồi z
    std::shared_ptr<const std::vector<int>> beside_;  // kBeside điểm quanh mỗi điểm
};

Scene read_scene(const cv::Mat3f& xyz_m, const Limits& limits = {});

Points select(const Points& points, const std::vector<int>& index);
Points transform(const Eigen::Matrix4d& pose, const Points& points);
Points downsample(const Points& points, double voxel);

// ICP điểm–điểm, chỉ ghép các cặp gần hơn `radius`.
Eigen::Matrix4d icp(const Points& source, const NearestTable& target, double radius,
                    const Eigen::Matrix4d& initial);

}  // namespace visionqc
