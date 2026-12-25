// Chương trình kiểm tra. Mã thoát: 0 OK, 1 cần người xem, 2 NG, 3 không đo được, 4 lỗi;
// nhiều file thì lấy mã cao nhất, nên 0 luôn có nghĩa là mọi file đều OK.
#include "visionqc/model.hpp"

#include <opencv2/imgcodecs.hpp>
#include <opencv2/imgproc.hpp>

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <exception>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <map>
#include <sstream>

namespace fs = std::filesystem;
using namespace visionqc;

namespace {

constexpr int kError = 4;
constexpr const char* kUsage =
    "Cách dùng:\n"
    "  visionqc build-model --out <mô hình.yml.gz> [--threshold <mm>] [--nearest <n>]\n"
    "                       [--cluster-radius <mm>] [--max-missing <tỉ lệ>]\n"
    "                       [--min-height <mm>] [--review-mm <mm>] <xyz.tiff...>\n"
    "  visionqc inspect --model <mô hình.yml.gz> [--threshold <mm>] [--log <file.csv>]\n"
    "                   [--heatmap-dir <thư mục>] <xyz.tiff...>\n"
    "Mã thoát: 0 OK, 1 cần người xem, 2 NG, 3 không đo được, 4 lỗi\n"
    "          (nhiều file: lấy mã cao nhất)\n";

struct Arguments {
    std::map<std::string, std::string> options;
    std::vector<std::string> files;

    std::string get(const std::string& name) const {
        const auto found = options.find(name);
        return found == options.end() ? "" : found->second;
    }
    std::string require(const std::string& name) const {
        if (get(name).empty()) throw std::invalid_argument("Thiếu " + name);
        return get(name);
    }
};

Arguments parse(int argc, char** argv, const std::vector<std::string>& allowed) {
    Arguments arguments;
    for (int i = 2; i < argc; ++i) {
        const std::string word = argv[i];
        if (word.rfind("--", 0) != 0) {
            arguments.files.push_back(word);
        } else if (std::find(allowed.begin(), allowed.end(), word) == allowed.end()) {
            throw std::invalid_argument("Tham số lạ: " + word);
        } else if (++i == argc) {
            throw std::invalid_argument("Thiếu giá trị cho " + word);
        } else {
            arguments.options[word] = argv[i];
        }
    }
    if (arguments.files.empty()) throw std::invalid_argument("Chưa có file XYZ nào");
    return arguments;
}

// Đọc trọn chuỗi thành số, để "0,5" hay "0.5mm" không bị hiểu thành số khác.
double to_number(const std::string& name, const std::string& text) {
    std::size_t used = 0;
    double value = 0;
    try {
        value = std::stod(text, &used);
    } catch (const std::exception&) {
        used = 0;
    }
    if (used == 0 || used != text.size() || !(value > 0) || std::isinf(value)) {
        throw std::invalid_argument(name + " phải là số lớn hơn 0, nhận được: " + text);
    }
    return value;
}

std::string quote(const std::string& text) {
    std::string out = "\"";
    for (const char c : text) out += c == '"' ? "\"\"" : std::string(1, c);
    return out + "\"";
}

std::string format(const char* pattern, double value) {
    char buffer[64];
    std::snprintf(buffer, sizeof buffer, pattern, value);
    return buffer;
}

// Lưu bản đồ sai lệch (.tiff, mm) và ảnh khoanh lỗi (.png); không ghi đè ảnh cũ,
// vì các thư mục khác nhau thường có file trùng tên (000.tiff).
std::string save_heatmap(const fs::path& dir, const std::string& source,
                         const Inspection& result, double threshold) {
    const std::string stem = fs::path(source).stem().string();
    fs::path target = dir / (stem + ".tiff");
    for (int copy = 2; fs::exists(target); ++copy) {
        target = dir / (stem + "_" + std::to_string(copy) + ".tiff");
    }
    cv::Mat1f heat;
    result.heat.convertTo(heat, CV_32F);

    constexpr int kScale = 2;
    cv::Mat1b level;
    result.heat.convertTo(level, CV_8U, 255.0 / (2.0 * threshold));
    cv::Mat3b picture;
    cv::applyColorMap(level, picture, cv::COLORMAP_INFERNO);
    cv::resize(picture, picture, {}, kScale, kScale, cv::INTER_NEAREST);
    const cv::Scalar white(255, 255, 255);
    for (const Defect& defect : result.defects) {
        const cv::Point center(defect.col * kScale, defect.row * kScale);
        cv::circle(picture, center, 24, white, 1, cv::LINE_AA);
        cv::putText(picture, format("%.2f mm", defect.peak_mm), center + cv::Point(28, 5),
                    cv::FONT_HERSHEY_SIMPLEX, 0.5, white, 1, cv::LINE_AA);
    }
    cv::putText(picture,
                std::string(to_string(result.verdict)) + format("  %.2f", *result.score_mm) +
                    format(" / %.2f mm", threshold),
                {10, 24}, cv::FONT_HERSHEY_SIMPLEX, 0.7, white, 1, cv::LINE_AA);
    if (!cv::imwrite(target.string(), heat, {cv::IMWRITE_TIFF_COMPRESSION, 1}) ||
        !cv::imwrite(fs::path(target).replace_extension(".png").string(), picture)) {
        throw std::runtime_error("Không ghi được ảnh " + target.string());
    }
    return target.string();
}

int build_model(const Arguments& arguments) {
    Model model;
    const std::string out = arguments.require("--out");
    if (const std::string text = arguments.get("--threshold"); !text.empty()) {
        model.threshold_mm = to_number("--threshold", text);
    }
    if (const std::string text = arguments.get("--review-mm"); !text.empty()) {
        model.review_mm = to_number("--review-mm", text);
        if (model.threshold_mm && *model.review_mm > *model.threshold_mm) {
            throw std::invalid_argument("--review-mm không được lớn hơn --threshold");
        }
    }
    if (const std::string text = arguments.get("--nearest"); !text.empty()) {
        const double value = to_number("--nearest", text);
        if (value != std::floor(value) || value > 1e6) {
            throw std::invalid_argument("--nearest phải là số nguyên");
        }
        model.nearest = int(value);
    }
    if (const std::string text = arguments.get("--cluster-radius"); !text.empty()) {
        model.limits.cluster_radius_mm = to_number("--cluster-radius", text);
    }
    if (const std::string text = arguments.get("--max-missing"); !text.empty()) {
        model.limits.max_missing_share = to_number("--max-missing", text);
    }
    if (const std::string text = arguments.get("--min-height"); !text.empty()) {
        model.limits.min_height_mm = to_number("--min-height", text);
    }
    for (const std::string& file : arguments.files) {
        try {
            model.templates.push_back(make_template(load_xyz(file), model.limits));
        } catch (const std::invalid_argument& error) {
            throw std::runtime_error(file + ": " + error.what());
        }
    }
    save_model(out, model);
    std::cout << "Đã lưu " << model.templates.size() << " mẫu vào " << out << "\n";
    return 0;
}

int inspect_files(const Arguments& arguments) {
    Model model = load_model(arguments.require("--model"));
    if (const std::string text = arguments.get("--threshold"); !text.empty()) {
        model.threshold_mm = to_number("--threshold", text);
    }
    if (!model.threshold_mm) {
        throw std::invalid_argument("Mô hình chưa có ngưỡng; hãy truyền --threshold <mm>");
    }
    check_model(model);
    const std::string heatmap_dir = arguments.get("--heatmap-dir");
    if (!heatmap_dir.empty()) fs::create_directories(heatmap_dir);

    std::ofstream log;
    if (const std::string path = arguments.get("--log"); !path.empty()) {
        const bool is_new = !fs::exists(path) || fs::file_size(path) == 0;
        log.open(path, std::ios::app);
        if (is_new) {
            log << "file,verdict,reason,score_mm,threshold_mm,defects,seconds,heatmap\n";
        }
        if (!log.flush()) throw std::runtime_error("Không ghi được log " + path);
    }

    int worst = 0;
    for (const std::string& file : arguments.files) {
        const auto start = std::chrono::steady_clock::now();
        std::string verdict = "ERROR", reason, score, heatmap;
        std::ostringstream defects;
        try {
            const Inspection result = inspect(load_xyz(file), model);
            verdict = to_string(result.verdict);
            reason = result.reason;
            if (result.score_mm) score = format("%.6f", *result.score_mm);
            for (const Defect& d : result.defects) {
                defects << (defects.tellp() ? ";" : "") << d.row << ":" << d.col << ":"
                        << format("%.3f", d.peak_mm) << ":" << format("%.2f", d.size_mm);
            }
            worst = std::max(worst, int(result.verdict));
            if (!heatmap_dir.empty() && result.score_mm) {
                heatmap = save_heatmap(heatmap_dir, file, result, *model.threshold_mm);
            }
        } catch (const std::exception& error) {
            verdict = "ERROR";
            reason = error.what();
            worst = kError;
        }
        const double seconds =
            std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
        std::cout << verdict << "  " << file << (reason.empty() ? "" : "  " + reason)
                  << (score.empty() ? "" : "  " + score + " mm") << "\n";
        if (log.is_open()) {
            log << quote(file) << "," << verdict << "," << quote(reason) << "," << score << ","
                << format("%.6f", *model.threshold_mm) << "," << defects.str() << ","
                << format("%.4f", seconds) << "," << quote(heatmap) << "\n";
            if (!log.flush()) throw std::runtime_error("Không ghi được log");
        }
    }
    return worst;
}

}  // namespace

int main(int argc, char** argv) {
    const std::string command = argc > 1 ? argv[1] : "";
    try {
        if (command == "build-model") {
            return build_model(parse(argc, argv, {"--out", "--threshold", "--nearest",
                                                  "--cluster-radius", "--max-missing", "--min-height",
                                                  "--review-mm"}));
        }
        if (command == "inspect") {
            return inspect_files(
                parse(argc, argv, {"--model", "--threshold", "--log", "--heatmap-dir"}));
        }
        if (command == "--help" || command == "-h") {
            std::cout << kUsage;
            return 0;
        }
        std::cerr << kUsage;
    } catch (const std::invalid_argument& error) {
        std::cerr << "Lỗi: " << error.what() << "\n" << kUsage;
    } catch (const std::exception& error) {
        std::cerr << "Lỗi: " << error.what() << "\n";
    }
    return kError;
}
