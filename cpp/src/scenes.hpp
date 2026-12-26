// Cảnh tổng hợp cho test và lệnh `visionqc demo`, giống tests/scenes.py: khối bậc thang trên nền nghiêng.
#pragma once

#include <opencv2/core.hpp>

#include <cmath>
#include <functional>
#include <vector>

constexpr double kPitch = 0.25;  // mm/pixel
constexpr int kSize = 200;

// edit(chiều cao, u, v) sửa chiều cao theo tọa độ gắn với vật.
using Edit = std::function<void(double&, double, double)>;

// Một vật trong khung hình: vị trí tâm (mm, tính từ góc trên bên trái), góc xoay, chỗ sửa.
struct Placed {
    double x_mm, y_mm, angle_deg = 0.0;
    Edit edit = {};
};

// Khung hình chứa nhiều vật trên cùng một khay nghiêng.
inline cv::Mat3f make_frame(cv::Size size, const std::vector<Placed>& parts,
                            double pitch = kPitch) {
    cv::Mat3f xyz(size);
    for (int row = 0; row < size.height; ++row) {
        for (int col = 0; col < size.width; ++col) {
            const double x = col * pitch, y = row * pitch;
            double top = 0.0;
            for (const Placed& part : parts) {
                const double a = part.angle_deg * CV_PI / 180.0;
                const double dx = x - part.x_mm, dy = y - part.y_mm;
                const double u = std::cos(a) * dx + std::sin(a) * dy;
                const double v = -std::sin(a) * dx + std::cos(a) * dy;
                double height = std::abs(u) < 15 && std::abs(v) < 5 ? 8.0 : 0.0;
                if (std::abs(u - 10) < 5 && std::abs(v) < 5) height = 5.0;
                if (std::abs(u + 5) < 3 && v >= 5 && v < 8) height = 4.0;
                if (part.edit) part.edit(height, u, v);
                top = std::max(top, height);
            }
            // Trừ nửa khung để tọa độ (0, 0, 0), nghĩa là mất điểm, không xuất hiện ở góc.
            xyz(row, col) = cv::Vec3f((x - size.width * pitch / 2) / 1000,
                                      (y - size.height * pitch / 2) / 1000,
                                      (500.0 + 0.1 * x - top) / 1000);
        }
    }
    return xyz;
}

inline cv::Mat3f make_scene(double angle_deg = 0.0, const Edit& edit = {}) {
    return make_frame({kSize, kSize}, {{kSize / 2 * kPitch, kSize / 2 * kPitch, angle_deg, edit}});
}
