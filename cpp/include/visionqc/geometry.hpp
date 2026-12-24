// Hình học của bộ kiểm tra: mặt nền, cụm điểm, giảm điểm và khớp ICP.
// Mọi khoảng cách tính bằng mm; ảnh XYZ đầu vào tính bằng mét.
// Các quy tắc phải khớp với src/visionqc/baseline3d.py.
#pragma once

#include <Eigen/Dense>
#include <opencv2/core.hpp>
#include <pcl/kdtree/kdtree_flann.h>
#include <pcl/point_types.h>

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

class NearestNeighbor {
public:
    explicit NearestNeighbor(const Points& points);

    // Bình phương khoảng cách tới điểm gần nhất và chỉ số của điểm đó.
    double nearest(const Eigen::Vector3d& query, int& index) const;
    std::vector<int> within(const Eigen::Vector3d& query, double radius) const;

private:
    pcl::KdTreeFLANN<pcl::PointXYZ> tree_;
};

Scene read_scene(const cv::Mat3f& xyz_m);

Points select(const Points& points, const std::vector<int>& index);
Points transform(const Eigen::Matrix4d& pose, const Points& points);
Points downsample(const Points& points, double voxel);

// ICP điểm–điểm; `target_points` là các điểm đã dựng nên `target`.
Eigen::Matrix4d icp(const Points& source, const Points& target_points,
                    const NearestNeighbor& target, double radius,
                    const Eigen::Matrix4d& initial);

}  // namespace visionqc
