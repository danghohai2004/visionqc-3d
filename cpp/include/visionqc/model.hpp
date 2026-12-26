// Đọc ảnh XYZ, ảnh màu và đọc, ghi file mô hình. Mọi file hỏng đều ném std::runtime_error.
#pragma once

#include "visionqc/inspector.hpp"

#include <string>

namespace visionqc {

// TIFF float32 ba kênh (X, Y, Z) tính bằng mét.
cv::Mat3f load_xyz(const std::string& path);

// Ảnh màu 8 bit, ba kênh (hoặc bốn, bỏ kênh trong suốt); trả về theo thứ tự BGR.
cv::Mat3b load_rgb(const std::string& path);

void save_model(const std::string& path, const Model& model);
Model load_model(const std::string& path);

}  // namespace visionqc
