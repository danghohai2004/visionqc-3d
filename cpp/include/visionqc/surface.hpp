// Mạng nhìn ảnh màu cùng bản đồ sai lệch, đọc từ file ONNX bằng OpenCV.
// Đầu vào phải được chuẩn bị giống hệt network_input trong src/visionqc/appearance.py.
#pragma once

#include <opencv2/core.hpp>
#include <opencv2/dnn.hpp>

#include <vector>

namespace visionqc {

// Vá các điểm ảnh chết: pixel sáng hoặc tối hơn hẳn mọi pixel kề, trừ nhiều nhất một pixel, được
// thay bằng trung vị của chúng. Vết xước mảnh một pixel vẫn được giữ, vì nó có hai pixel kề giống nó.
// Phải giống repair_dead_pixels trong src/visionqc/inspection.py.
cv::Mat3b repair_dead_pixels(const cv::Mat3b& bgr);

class SurfaceNetwork {
public:
    // Nội dung file ONNX; ném std::invalid_argument nếu không đọc được.
    explicit SurfaceNetwork(std::vector<uchar> onnx);
    const std::vector<uchar>& onnx() const { return onnx_; }

    // Xác suất lỗi của từng pixel. Ném lỗi nếu mạng không chạy được với ảnh cỡ này hoặc
    // trả về số không phải xác suất. Không gọi từ nhiều luồng, kể cả trên bản sao.
    cv::Mat1f probability(const cv::Mat3b& bgr, const cv::Mat1d& heat_mm) const;

private:
    std::vector<uchar> onnx_;
    mutable cv::dnn::Net net_;
};

}  // namespace visionqc
