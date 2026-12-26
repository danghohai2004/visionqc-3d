// Chương trình kiểm tra. Mã thoát: 0 OK, 1 cần người xem, 2 NG, 3 không đo được, 4 lỗi;
// nhiều file thì lấy mã cao nhất, nên 0 luôn có nghĩa là mọi file đều OK.
#include "scenes.hpp"
#include "visionqc/model.hpp"

#include <opencv2/imgcodecs.hpp>
#include <opencv2/imgproc.hpp>

#include <omp.h>

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <ctime>
#include <exception>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <map>
#include <sstream>
#include <tuple>

namespace fs = std::filesystem;
using namespace visionqc;

namespace {

constexpr int kError = 4;
constexpr const char* kLogHeader =
    "time,file,part,row,col,verdict,reason,score_mm,appearance,threshold_mm,defects,seconds,heatmap";
constexpr const char* kUsage =
    "Cách dùng:\n"
    "  visionqc demo [thư mục]\n"
    "    kiểm tra bốn sản phẩm tự tạo, không cần dữ liệu; ghi vào visionqc-demo nếu không chỉ thư mục\n"
    "  visionqc build-model --out <mô hình.yml.gz> [--threshold <mm>] [--nearest <n>]\n"
    "                       [--cluster-radius <mm>] [--max-missing <tỉ lệ>]\n"
    "                       [--min-height <mm>] [--review-mm <mm>]\n"
    "                       [--network <mạng.onnx> --review-network <0–1>\n"
    "                        --brightness-min <x> --brightness-max <x>\n"
    "                        --network-tile <pixel>] <xyz.tiff...>\n"
    "  visionqc inspect --model <mô hình.yml.gz> [--threshold <mm>] [--log <file.csv>]\n"
    "                   [--rgb-dir <thư mục>] [--heatmap-dir <thư mục>] [--multi]\n"
    "                   <xyz.tiff...> | --stdin\n"
    "  --rgb-dir: nơi có ảnh màu <tên file XYZ>.png; phải có khi mô hình có mạng\n"
    "  --multi: ảnh có nhiều sản phẩm nằm rời nhau, mỗi sản phẩm một kết luận\n"
    "  --stdin: chạy thường trực, chỉ nạp mô hình một lần. Mỗi dòng gửi vào là một file XYZ;\n"
    "           trả lời xong file nào thì in ngay \"DONE  <mã>  <file>\"\n"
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
        } else if (word == "--multi" || word == "--stdin") {
            arguments.options[word] = "1";
        } else if (++i == argc) {
            throw std::invalid_argument("Thiếu giá trị cho " + word);
        } else {
            arguments.options[word] = argv[i];
        }
    }
    const bool waits = arguments.options.count("--stdin");
    if (waits && !arguments.files.empty()) {
        throw std::invalid_argument("Đã dùng --stdin thì không truyền file trên dòng lệnh");
    }
    if (!waits && arguments.files.empty()) throw std::invalid_argument("Chưa có file XYZ nào");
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

int to_whole_number(const std::string& name, const std::string& text) {
    const double value = to_number(name, text);
    if (value != std::floor(value) || value > 1e6) {
        throw std::invalid_argument(name + " phải là số nguyên");
    }
    return int(value);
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

// Giờ địa phương kèm múi giờ, để lần lại được từng sản phẩm theo ca.
std::string now() {
    const std::time_t seconds = std::time(nullptr);
    std::tm local{};
    localtime_r(&seconds, &local);
    char buffer[32];
    std::strftime(buffer, sizeof buffer, "%Y-%m-%dT%H:%M:%S%z", &local);
    return buffer;
}

constexpr int kScale = 2;  // ảnh cho người xem được phóng gấp đôi

// Khoanh các vùng lỗi và ghi kết luận. Trên bản đồ sai lệch chỉ có lỗi hình dạng; trên ảnh
// màu thì vòng đỏ là lỗi hình dạng, vòng vàng là chỗ mạng nghi ngờ.
void annotate(cv::Mat3b& picture, const std::vector<PartResult>& parts, double threshold,
              bool multi, bool is_colour) {
    const cv::Scalar white(255, 255, 255), red(0, 0, 255), yellow(0, 255, 255);
    const auto write = [&](const std::string& text, cv::Point at, double size) {
        for (const auto& [colour, width] : {std::pair(cv::Scalar(0, 0, 0), 3), {white, 1}}) {
            cv::putText(picture, text, at, cv::FONT_HERSHEY_SIMPLEX, size, colour, width, cv::LINE_AA);
        }
    };
    for (std::size_t i = 0; i < parts.size(); ++i) {
        const Inspection& result = parts[i].inspection;
        for (const Defect& defect : result.defects) {
            const bool is_shape = defect.kind == DefectKind::Shape;
            if (!is_shape && !is_colour) continue;
            const cv::Point center(defect.col * kScale, defect.row * kScale);
            // Hai loại hay trùng chỗ nhau, nên vòng vàng to hơn để không che vòng đỏ.
            cv::circle(picture, center, is_shape ? 24 : 30, !is_colour ? white : is_shape ? red : yellow, 2);
            if (is_shape) write(format("%.2f mm", defect.peak), center + cv::Point(28, 5), 0.5);
        }
        std::string text = to_string(result.verdict);
        text += result.score_mm ? format("  %.2f", *result.score_mm) + format(" / %.2f mm", threshold)
                                : "  " + result.reason;
        if (result.appearance) text += format("  surface %.2f", *result.appearance);
        if (multi) {
            const cv::Point center(parts[i].col * kScale, parts[i].row * kScale);
            write(std::to_string(i + 1) + "  " + text, center + cv::Point(-90, 0), 0.5);
        } else {
            write(text, {10, 24}, 0.7);
        }
    }
}

// Lưu bản đồ sai lệch (<tên>.tiff, mm), ảnh vẽ lại nó (<tên>.png) và, nếu có ảnh màu,
// <tên>_colour.png. Không ghi đè ảnh cũ, vì các thư mục khác nhau thường có file trùng tên
// (000.tiff). `parts` có ít nhất một vật đo được; `multi` thì đánh số từng vật.
std::string save_pictures(const fs::path& dir, const std::string& source, const cv::Mat3b& bgr,
                          const std::vector<PartResult>& parts, double threshold, bool multi) {
    const std::string stem = fs::path(source).stem().string();
    std::string name = stem;
    const auto taken = [&](const char* ending) { return fs::exists(dir / (name + ending)); };
    for (int copy = 2; taken(".tiff") || taken(".png") || taken("_colour.png"); ++copy) {
        name = stem + "_" + std::to_string(copy);
    }
    const auto save = [&](const char* ending, const cv::Mat& image) {
        const std::string path = (dir / (name + ending)).string();
        // Mặc định OpenCV nén TIFF; 1 là không nén.
        if (!cv::imwrite(path, image, {cv::IMWRITE_TIFF_COMPRESSION, 1})) {
            throw std::runtime_error("Không ghi được ảnh " + path);
        }
        return path;
    };
    cv::Mat1d whole;
    for (const PartResult& part : parts) {
        const cv::Mat1d& heat = part.inspection.heat;
        if (!heat.empty()) whole = whole.empty() ? heat.clone() : cv::Mat1d(cv::max(whole, heat));
    }
    cv::Mat1b level;
    whole.convertTo(level, CV_8U, 255.0 / (2.0 * threshold));
    cv::Mat3b picture;
    cv::applyColorMap(level, picture, cv::COLORMAP_INFERNO);
    cv::resize(picture, picture, {}, kScale, kScale, cv::INTER_NEAREST);
    annotate(picture, parts, threshold, multi, false);
    save(".png", picture);
    if (!bgr.empty()) {
        cv::resize(bgr, picture, {}, kScale, kScale);
        annotate(picture, parts, threshold, multi, true);
        save("_colour.png", picture);
    }
    cv::Mat1f heat;
    whole.convertTo(heat, CV_32F);
    return save(".tiff", heat);
}

// Mở log để ghi tiếp. File của bản cũ có cột khác thì báo lỗi, không trộn hai kiểu cột.
std::ofstream open_log(const std::string& path) {
    const bool is_new = !fs::exists(path) || fs::file_size(path) == 0;
    if (!is_new) {
        std::string header;
        std::getline(std::ifstream(path), header);
        if (header != kLogHeader) {
            throw std::runtime_error("Log " + path + " có các cột khác; hãy dùng file mới");
        }
    }
    std::ofstream log(path, std::ios::app);
    if (is_new) log << kLogHeader << "\n";
    if (!log.flush()) throw std::runtime_error("Không ghi được log " + path);
    return log;
}

// Mạng và các giới hạn của nó phải đi cùng nhau. Cỡ ảnh lúc học lấy từ các mẫu tham chiếu.
std::optional<Appearance> read_network(const Arguments& arguments) {
    const char* names[] = {"--network", "--review-network", "--brightness-min", "--brightness-max",
                           "--network-tile"};
    if (std::none_of(std::begin(names), std::end(names),
                     [&](const char* name) { return arguments.options.count(name); })) {
        return {};
    }
    const std::string path = arguments.require("--network");
    const auto number = [&](const char* name) { return to_number(name, arguments.require(name)); };
    const double review = number("--review-network");
    const double darkest = number("--brightness-min"), brightest = number("--brightness-max");
    const int tile = to_whole_number("--network-tile", arguments.require("--network-tile"));
    std::ifstream file(path, std::ios::binary);
    if (!file) throw std::runtime_error("Không mở được " + path);
    const cv::Size size = load_xyz(arguments.files.front()).size();
    Appearance appearance{
        SurfaceNetwork({std::istreambuf_iterator<char>(file), {}}), review, darkest, brightest, size,
        tile};
    check_appearance(appearance);
    // Chạy thử: mạng không hợp với hai cỡ ảnh này thì phải biết ngay, không đợi tới trạm.
    for (const cv::Size& seen : {size, cv::Size(tile, tile)}) {
        appearance.network.probability(cv::Mat3b::zeros(seen), cv::Mat1d::zeros(seen));
    }
    return appearance;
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
        model.nearest = to_whole_number("--nearest", text);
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
    model.appearance = read_network(arguments);
    for (const std::string& file : arguments.files) {
        try {
            const cv::Mat3f xyz = load_xyz(file);
            if (model.appearance && xyz.size() != model.appearance->image_size) {
                throw std::invalid_argument("khác cỡ ảnh tham chiếu đầu tiên");
            }
            model.templates.push_back(make_template(xyz, model.limits));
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
    const std::string rgb_dir = arguments.get("--rgb-dir");
    if (model.appearance && rgb_dir.empty()) {
        throw std::invalid_argument("Mô hình có mạng nhìn bề mặt; hãy truyền --rgb-dir <thư mục>");
    }
    if (!model.appearance && !rgb_dir.empty()) {
        throw std::invalid_argument("Mô hình không có mạng nên không dùng được --rgb-dir");
    }
    const std::string heatmap_dir = arguments.get("--heatmap-dir");
    if (!heatmap_dir.empty()) fs::create_directories(heatmap_dir);
    const bool multi = !arguments.get("--multi").empty();
    std::ofstream log;
    if (const std::string path = arguments.get("--log"); !path.empty()) log = open_log(path);

    // Trả về mã của riêng file này.
    const auto handle = [&](const std::string& file) {
        int worst = 0;
        const auto start = std::chrono::steady_clock::now();
        std::vector<PartResult> parts;
        std::string error, heatmap;
        try {
            const cv::Mat3f xyz = load_xyz(file);
            cv::Mat3b bgr;
            if (!rgb_dir.empty()) {
                bgr = load_rgb((fs::path(rgb_dir) / (fs::path(file).stem().string() + ".png")).string());
            }
            if (multi) {
                parts = inspect_frame(xyz, model, bgr);
            } else {
                parts.push_back({0, 0, inspect(xyz, model, bgr)});
            }
            const bool measured = std::any_of(parts.begin(), parts.end(), [](const auto& part) {
                return part.inspection.score_mm.has_value();
            });
            if (!heatmap_dir.empty() && measured) {
                heatmap = save_pictures(heatmap_dir, file, bgr, parts, *model.threshold_mm, multi);
            }
        } catch (const std::exception& problem) {
            error = problem.what();
            parts.clear();
            worst = kError;
        }
        const double seconds =
            std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
        // Mỗi vật một dòng; khung trống hoặc file hỏng vẫn có một dòng để không ai bỏ sót.
        const bool numbered = multi && !parts.empty();
        if (parts.empty()) {
            const std::string reason = error.empty() ? "no_part" : error;
            parts.push_back({0, 0, {Verdict::UNMEASURABLE, reason, {}, {}, {}}});
        }
        for (std::size_t i = 0; i < parts.size(); ++i) {
            const Inspection& result = parts[i].inspection;
            worst = std::max(worst, int(result.verdict));
            const std::string verdict = error.empty() ? to_string(result.verdict) : "ERROR";
            const std::string score = result.score_mm ? format("%.6f", *result.score_mm) : "";
            // Điểm bề mặt của hàng tốt có thể rất nhỏ, nên không ghi theo số chữ số cố định.
            const std::string surface = result.appearance ? format("%.6g", *result.appearance) : "";
            std::ostringstream place, defects;
            if (numbered) place << i + 1 << "," << parts[i].row << "," << parts[i].col;
            else place << ",,";
            for (const Defect& d : result.defects) {
                defects << (defects.tellp() ? ";" : "") << d.row << ":" << d.col << ":"
                        << format("%.3f", d.peak) << ":" << format("%.2f", d.size_mm)
                        << (d.kind == DefectKind::Shape ? ":shape" : ":appearance");
            }
            std::cout << verdict << "  " << file << (numbered ? " #" + std::to_string(i + 1) : "")
                      << (result.reason.empty() ? "" : "  " + result.reason)
                      << (score.empty() ? "" : "  " + score + " mm")
                      << (surface.empty() ? "" : "  surface " + surface) << "\n";
            if (log.is_open()) {
                log << now() << "," << quote(file) << "," << place.str() << "," << verdict << ","
                    << quote(result.reason) << "," << score << "," << surface << ","
                    << format("%.6f", *model.threshold_mm) << "," << defects.str() << ","
                    << format("%.4f", seconds) << "," << quote(heatmap) << "\n";
            }
        }
        if (log.is_open() && !log.flush()) throw std::runtime_error("Không ghi được log");
        return worst;
    };

    int worst = 0;
    for (const std::string& file : arguments.files) worst = std::max(worst, handle(file));
    if (!arguments.get("--stdin").empty()) {
        for (std::string file; std::getline(std::cin, file);) {
            if (file.empty()) continue;
            const int code = handle(file);
            // Đẩy ra ngay: bên nhận đang chờ để gạt hàng, không đợi được bộ đệm đầy.
            std::cout << "DONE  " << code << "  " << file << std::endl;
            worst = std::max(worst, code);
        }
    }
    return worst;
}

// Chạy trọn đường đi thật trên bốn ảnh quét tự tạo: ghi file, tạo mô hình, kiểm tra, vẽ ảnh.
// Trả 0 khi cả bốn ra đúng kết luận, nên cũng dùng để biết đã cài đúng chưa.
int demo(int argc, char** argv) {
    const std::string dir_name = argc > 2 ? argv[2] : "visionqc-demo";
    if (argc > 3 || dir_name.rfind("--", 0) == 0) {
        throw std::invalid_argument("demo chỉ nhận một thư mục");
    }
    const fs::path dir = dir_name;
    fs::create_directories(dir);
    Model model;
    for (const double angle : {0.0, 5.0}) {
        model.templates.push_back(make_template(make_scene(angle), model.limits));
    }
    model.review_mm = 0.5;
    model.threshold_mm = 0.9;
    save_model((dir / "model.yml.gz").string(), model);

    const auto dent = [](double depth) {
        return [depth](double& height, double u, double v) {
            if (std::hypot(u + 8, v) < 2.5) height -= depth;
        };
    };
    const std::tuple<const char*, Edit, int> parts[] = {
        {"good", {}, 0},
        {"shallow_dent", dent(0.8), 1},
        {"deep_dent", dent(2.0), 2},
        {"empty_tray", [](double& height, double, double) { height = 0; }, 3},
    };
    bool as_expected = true;
    for (const auto& [name, edit, expected] : parts) {
        const std::string path = (dir / (std::string(name) + ".tiff")).string();
        cv::Mat bgr;
        cv::cvtColor(make_scene(0, edit), bgr, cv::COLOR_RGB2BGR);
        // 1 là không nén: mặc định của OpenCV cho float ba kênh là nén màu, làm hỏng tọa độ.
        if (!cv::imwrite(path, bgr, {cv::IMWRITE_TIFF_COMPRESSION, 1})) {
            throw std::runtime_error("Không ghi được " + path);
        }
        as_expected &= inspect_files({{{"--model", (dir / "model.yml.gz").string()},
                                       {"--heatmap-dir", (dir / "pictures").string()}},
                                      {path}}) == expected;
    }
    if (!as_expected) throw std::runtime_error("demo ra kết luận khác dự kiến; bản cài này có lỗi");
    std::cout << "Ảnh khoanh lỗi: " << (dir / "pictures").string() << "\n";
    return 0;
}

}  // namespace

int main(int argc, char** argv) {
    const std::string command = argc > 1 ? argv[1] : "";
    cv::setNumThreads(omp_get_max_threads());  // để OMP_NUM_THREADS giới hạn cả phần của OpenCV
    try {
        if (command == "build-model") {
            return build_model(parse(argc, argv, {"--out", "--threshold", "--nearest",
                                                  "--cluster-radius", "--max-missing", "--min-height",
                                                  "--review-mm", "--network", "--review-network",
                                                  "--brightness-min", "--brightness-max",
                                                  "--network-tile"}));
        }
        if (command == "inspect") {
            return inspect_files(
                parse(argc, argv, {"--model", "--threshold", "--log", "--rgb-dir", "--heatmap-dir",
                                   "--multi", "--stdin"}));
        }
        if (command == "demo") return demo(argc, argv);
        if (command == "--version") {
            std::cout << VISIONQC_VERSION << "\n";
            return 0;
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
