// Cảnh tổng hợp giống tests/scenes.py: khối bậc thang trên nền nghiêng.
#pragma once

#include <opencv2/core.hpp>

#include <cmath>
#include <functional>

constexpr double kPitch = 0.25;  // mm/pixel
constexpr int kSize = 200;

// edit(chiều cao, u, v) sửa chiều cao theo tọa độ gắn với vật.
using Edit = std::function<void(double&, double, double)>;

inline cv::Mat3f make_scene(double angle_deg = 0.0, const Edit& edit = {}) {
    cv::Mat3f xyz(kSize, kSize);
    const double a = angle_deg * CV_PI / 180.0;
    for (int row = 0; row < kSize; ++row) {
        for (int col = 0; col < kSize; ++col) {
            const double x = (col - kSize / 2) * kPitch, y = (row - kSize / 2) * kPitch;
            const double u = std::cos(a) * x + std::sin(a) * y;
            const double v = -std::sin(a) * x + std::cos(a) * y;
            double height = std::abs(u) < 15 && std::abs(v) < 5 ? 8.0 : 0.0;
            if (std::abs(u - 10) < 5 && std::abs(v) < 5) height = 5.0;
            if (std::abs(u + 5) < 3 && v >= 5 && v < 8) height = 4.0;
            if (edit) edit(height, u, v);
            xyz(row, col) = cv::Vec3f(x / 1000, y / 1000, (500.0 + 0.1 * x - height) / 1000);
        }
    }
    return xyz;
}
