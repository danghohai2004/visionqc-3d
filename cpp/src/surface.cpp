#include "visionqc/surface.hpp"

#include <opencv2/imgproc.hpp>

#include <algorithm>
#include <array>
#include <stdexcept>
#include <string>
#include <utility>

namespace visionqc {
namespace {

constexpr int kDeadGap = 40;  // mức xám; ảnh sạch có trung bình 1–3 pixel như vậy, phần lớn là bụi trên khay
constexpr double kMaxHeat = 2.0;  // mm; lệch hơn mức này thì phép đo hình dạng đã tự loại

}  // namespace

cv::Mat3b repair_dead_pixels(const cv::Mat3b& bgr) {
    cv::Mat3b padded, out = bgr.clone();
    cv::copyMakeBorder(bgr, padded, 1, 1, 1, 1, cv::BORDER_REFLECT_101);
    constexpr int around[8][2] = {{-1, -1}, {-1, 0}, {-1, 1}, {0, -1}, {0, 1}, {1, -1}, {1, 0}, {1, 1}};
#pragma omp parallel for
    for (int row = 0; row < bgr.rows; ++row) {
        for (int col = 0; col < bgr.cols; ++col) {
            const cv::Vec3b& pixel = bgr(row, col);
            const auto beside = [&](int k) -> const cv::Vec3b& {
                return padded(row + 1 + around[k][0], col + 1 + around[k][1]);
            };
            const auto dead = [&](int c) {
                int not_darker = 0, not_brighter = 0;
                for (int k = 0; k < 8 && (not_darker < 2 || not_brighter < 2); ++k) {
                    not_darker += beside(k)[c] >= pixel[c] - kDeadGap;
                    not_brighter += beside(k)[c] <= pixel[c] + kDeadGap;
                }
                return not_darker < 2 || not_brighter < 2;
            };
            if (!dead(0) && !dead(1) && !dead(2)) continue;
            for (int c = 0; c < 3; ++c) {
                std::array<int, 8> values;
                for (int k = 0; k < 8; ++k) values[k] = beside(k)[c];
                std::sort(values.begin(), values.end());
                out(row, col)[c] = uchar((values[3] + values[4]) / 2);
            }
        }
    }
    return out;
}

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
