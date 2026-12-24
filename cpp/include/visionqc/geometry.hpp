// Hình học của bộ kiểm tra: mặt nền, cụm điểm, giảm điểm và khớp ICP.
// Mọi khoảng cách tính bằng mm; ảnh XYZ đầu vào tính bằng mét.
// Các quy tắc phải khớp với src/visionqc/baseline3d.py.
#pragma once

#include <Eigen/Dense>
#include <opencv2/core.hpp>

#include <memory>
#include <vector>

namespace visionqc {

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

    // Điểm gần nhất của từng điểm hỏi. Hỏi cả loạt nhanh hơn hỏi từng điểm 3–7 lần.
    struct Matches {
        std::vector<int> index;
        std::vector<double> squared;  // bình phương khoảng cách
    };
    Matches nearest(const Points& queries) const;
    std::vector<int> within(const Eigen::Vector3d& query, double radius) const;

private:
    struct Tree;
    std::shared_ptr<const Tree> tree_;
};

Scene read_scene(const cv::Mat3f& xyz_m);

Points select(const Points& points, const std::vector<int>& index);
Points transform(const Eigen::Matrix4d& pose, const Points& points);
Points downsample(const Points& points, double voxel);

// ICP điểm–điểm, chỉ ghép các cặp gần hơn `radius`.
Eigen::Matrix4d icp(const Points& source, const NearestNeighbor& target, double radius,
                    const Eigen::Matrix4d& initial);

}  // namespace visionqc
