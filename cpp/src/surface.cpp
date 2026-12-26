#include "visionqc/surface.hpp"

#include <algorithm>
#include <stdexcept>
#include <string>
#include <utility>

namespace visionqc {
namespace {

constexpr double kMaxHeat = 2.0;  // mm; lệch hơn mức này thì phép đo hình dạng đã tự loại

}  // namespace

SurfaceNetwork::SurfaceNetwork(std::vector<uchar> onnx) : onnx_(std::move(onnx)) {
    try {
        if (!onnx_.empty()) net_ = cv::dnn::readNetFromONNX(onnx_);
    } catch (const cv::Exception& error) {
        throw std::invalid_argument(std::string("Không đọc được mạng: ") + error.what());
    }
    if (net_.empty()) throw std::invalid_argument("Không đọc được mạng: file rỗng");
}

cv::Mat1f SurfaceNetwork::probability(const cv::Mat3b& bgr, const cv::Mat1d& heat_mm) const {
    CV_Assert(bgr.size() == heat_mm.size());
    const int shape[] = {1, 4, bgr.rows, bgr.cols};  // đỏ, lục, lam (0–1), sai lệch (mm)
    cv::Mat1f input(4, shape);
    float* channel[4];
    for (int c = 0; c < 4; ++c) channel[c] = input.ptr<float>(0, c);
    for (int row = 0; row < bgr.rows; ++row) {
        for (int col = 0; col < bgr.cols; ++col) {
            const cv::Vec3b& pixel = bgr(row, col);
            for (int c = 0; c < 3; ++c) *channel[c]++ = float(pixel[2 - c]) / 255;
            *channel[3]++ = float(std::clamp(heat_mm(row, col), 0.0, kMaxHeat));
        }
    }
    net_.setInput(input);
    const cv::Mat output = net_.forward();
    if (output.type() != CV_32F || output.total() != bgr.total()) {
        throw std::runtime_error("Mạng không trả về một xác suất cho mỗi pixel");
    }
    const cv::Mat1f seen = output.reshape(1, bgr.rows).clone();  // bộ nhớ của output bị dùng lại
    // NaN phải bị chặn ở đây: "NaN > ngưỡng" luôn sai nên lỗi nào cũng thành OK.
    if (!cv::checkRange(seen, true, nullptr, 0.0, 1.0 + 1e-5)) {
        throw std::runtime_error("Mạng trả về số không phải xác suất");
    }
    return seen;
}

}  // namespace visionqc
