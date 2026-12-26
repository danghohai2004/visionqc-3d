#include "scenes.hpp"
#include "visionqc/model.hpp"

#include <gtest/gtest.h>
#include <opencv2/imgcodecs.hpp>
#include <opencv2/imgproc.hpp>

#include <filesystem>
#include <fstream>

using namespace visionqc;
namespace fs = std::filesystem;

namespace {

class ModelFile : public testing::Test {
protected:
    void SetUp() override {
        dir_ = fs::temp_directory_path() /
               (std::string("visionqc_") +
                testing::UnitTest::GetInstance()->current_test_info()->name());
        fs::remove_all(dir_);
        fs::create_directories(dir_);
    }
    void TearDown() override { fs::remove_all(dir_); }
    std::string path(const std::string& name) const { return (dir_ / name).string(); }

private:
    fs::path dir_;
};

}  // namespace

TEST_F(ModelFile, RoundTripKeepsEverything) {
    Model model{{make_template(make_scene(0)), make_template(make_scene(5))}, 9, 0.625,
                {3.0, 0.35, 4.0}, 0.25};
    save_model(path("m.yml.gz"), model);
    const Model loaded = load_model(path("m.yml.gz"));
    EXPECT_EQ(loaded.nearest, 9);
    EXPECT_EQ(loaded.threshold_mm, 0.625);
    EXPECT_EQ(loaded.review_mm, 0.25);
    EXPECT_EQ(loaded.limits.cluster_radius_mm, 3.0);
    EXPECT_EQ(loaded.limits.max_missing_share, 0.35);
    EXPECT_EQ(loaded.limits.min_height_mm, 4.0);
    ASSERT_EQ(loaded.templates.size(), 2u);
    for (int i : {0, 1}) {
        EXPECT_EQ(loaded.templates[i].fine.points(), model.templates[i].fine.points());
        EXPECT_EQ(loaded.templates[i].coarse.points(), model.templates[i].coarse.points());
        EXPECT_NEAR(model.templates[i].pixel_mm, kPitch, 0.01);
        EXPECT_EQ(loaded.templates[i].pixel_mm, model.templates[i].pixel_mm);
    }
    // Bảng tra không nằm trong file: dựng lại lúc nạp phải cho đúng kết quả cũ.
    EXPECT_EQ(inspect(make_scene(17), loaded).score_mm, inspect(make_scene(17), model).score_mm);
    model.threshold_mm.reset();
    model.review_mm.reset();
    save_model(path("n.yml.gz"), model);
    EXPECT_FALSE(load_model(path("n.yml.gz")).threshold_mm.has_value());
    EXPECT_FALSE(load_model(path("n.yml.gz")).review_mm.has_value());
}

TEST_F(ModelFile, RejectsMissingOrBrokenModel) {
    EXPECT_THROW(load_model(path("none.yml.gz")), std::runtime_error);
    std::ofstream(path("text.yml.gz")) << "không phải mô hình";
    EXPECT_THROW(load_model(path("text.yml.gz")), std::runtime_error);
    std::ofstream(path("other.yml")) << "%YAML:1.0\n---\nname: khác\n";
    EXPECT_THROW(load_model(path("other.yml")), std::runtime_error);

    save_model(path("m.yml.gz"), {{make_template(make_scene())}, 7, 0.5});
    fs::resize_file(path("m.yml.gz"), fs::file_size(path("m.yml.gz")) / 2);
    EXPECT_THROW(load_model(path("m.yml.gz")), std::runtime_error);
}

TEST_F(ModelFile, RejectsModelFromAnOlderMethod) {
    // Ngưỡng của cách đo cũ cao hơn nên dùng lại sẽ bỏ sót lỗi mà không báo gì.
    save_model(path("m.yml"), {{make_template(make_scene())}, 7, 0.5});
    for (const std::string method : {"", "method: 4\n"}) {  // 4: khớp bằng mọi điểm
        std::ifstream in(path("m.yml"));
        std::ofstream out(path("old.yml"));
        bool found = false;
        for (std::string line; std::getline(in, line);) {
            if (line.rfind("method:", 0) == 0) {
                found = true;
                out << method;
            } else {
                out << line << "\n";
            }
        }
        out.close();
        EXPECT_TRUE(found);
        try {
            load_model(path("old.yml"));
            FAIL() << "phải từ chối mô hình cũ: " << method;
        } catch (const std::runtime_error& error) {
            EXPECT_NE(std::string(error.what()).find("hãy tạo lại mô hình"), std::string::npos);
        }
    }
}

TEST_F(ModelFile, RejectsAPointFarFromTheRest) {
    // Bảng tra phủ hết đám mây; một tọa độ hỏng không được làm chương trình đòi cả terabyte.
    Model model{{make_template(make_scene())}, 7, 0.5};
    Points points = model.templates[0].fine.points();
    points(0, 0) = 1e9;
    model.templates[0].fine = NearestNeighbor(points);
    EXPECT_THROW(save_model(path("m.yml"), model), std::runtime_error);
}

TEST_F(ModelFile, RejectsReferenceWithoutItsScale) {
    // Thiếu số này thì ảnh nào cũng bị coi là sai cỡ mà không ai biết lỗi ở mô hình.
    for (const double pixel_mm : {0.0, -0.2, std::nan("")}) {
        Model model{{make_template(make_scene())}, 7, 0.5};
        model.templates[0].pixel_mm = pixel_mm;
        EXPECT_THROW(save_model(path("m.yml"), model), std::runtime_error) << pixel_mm;
    }
}

TEST_F(ModelFile, RoundTripKeepsTheNetwork) {
    std::ifstream file(TEST_DATA_DIR "/wide.onnx", std::ios::binary);
    const std::vector<uchar> onnx{std::istreambuf_iterator<char>(file), {}};
    ASSERT_NE(onnx.size() % 4, 0u);  // độ dài lẻ: số byte phải được giữ đúng
    Model model{{make_template(make_scene())}, 7, 0.5};
    model.appearance = Appearance{SurfaceNetwork(onnx), 0.3387272870540619, 61.5, 203.25, {64, 48}, 32};
    save_model(path("m.yml.gz"), model);
    const Model loaded = load_model(path("m.yml.gz"));
    ASSERT_TRUE(loaded.appearance.has_value());
    EXPECT_EQ(loaded.appearance->network.onnx(), onnx);
    EXPECT_EQ(loaded.appearance->review, 0.3387272870540619);
    EXPECT_EQ(loaded.appearance->brightness_min, 61.5);
    EXPECT_EQ(loaded.appearance->brightness_max, 203.25);
    EXPECT_EQ(loaded.appearance->image_size, cv::Size(64, 48));
    EXPECT_EQ(loaded.appearance->tile, 32);
}

TEST_F(ModelFile, RejectsANetworkWithoutItsLimits) {
    // Bỏ qua mạng một cách lặng lẽ thì trạm báo OK cho lỗi bề mặt mà không ai biết.
    std::ifstream file(TEST_DATA_DIR "/marker.onnx", std::ios::binary);
    const std::vector<uchar> onnx{std::istreambuf_iterator<char>(file), {}};
    Model model{{make_template(make_scene())}, 7, 0.5};
    model.appearance = Appearance{SurfaceNetwork(onnx), 0.5, 40, 220, {200, 200}, 144};
    save_model(path("m.yml"), model);
    for (const std::string key : {"review:", "brightness_min:", "brightness_max:", "width:", "height:",
                                 "tile:", "network_bytes:"}) {
        std::ifstream in(path("m.yml"));
        std::ofstream out(path("cut.yml"));
        int removed = 0;
        for (std::string line; std::getline(in, line);) {
            const std::size_t start = line.find_first_not_of(' ');
            if (start != std::string::npos && line.compare(start, key.size(), key) == 0) ++removed;
            else out << line << "\n";
        }
        out.close();
        EXPECT_EQ(removed, 1) << key;
        EXPECT_THROW(load_model(path("cut.yml")), std::runtime_error) << key;
    }
}

TEST_F(ModelFile, ReportsUnwritableModel) {
    EXPECT_THROW(save_model(path("no/such/dir/m.yml.gz"), {{make_template(make_scene())}, 7, 0.5}),
                 std::runtime_error);
}

TEST_F(ModelFile, LoadsXyzInChannelOrder) {
    const cv::Mat3f xyz = make_scene();
    cv::Mat3f stored;
    cv::cvtColor(xyz, stored, cv::COLOR_RGB2BGR);  // imwrite đảo lại khi ghi TIFF
    // Mặc định OpenCV nén LogLuv (mất mát) cho float ba kênh; 1 là không nén.
    cv::imwrite(path("a.tiff"), stored, {cv::IMWRITE_TIFF_COMPRESSION, 1});
    EXPECT_EQ(cv::norm(load_xyz(path("a.tiff")), xyz, cv::NORM_INF), 0.0);
}

TEST_F(ModelFile, RejectsBadXyz) {
    EXPECT_THROW(load_xyz(path("none.tiff")), std::runtime_error);
    std::ofstream(path("text.tiff")) << "hỏng";
    EXPECT_THROW(load_xyz(path("text.tiff")), std::runtime_error);
    cv::imwrite(path("rgb.tiff"), cv::Mat3b(20, 20, cv::Vec3b(1, 2, 3)));
    EXPECT_THROW(load_xyz(path("rgb.tiff")), std::runtime_error);
    cv::imwrite(path("depth.tiff"), cv::Mat1f(20, 20, 1.0f));
    EXPECT_THROW(load_xyz(path("depth.tiff")), std::runtime_error);
}

TEST_F(ModelFile, LoadsRgbWithOrWithoutTransparency) {
    const cv::Mat3b image(20, 30, cv::Vec3b(1, 2, 3));
    cv::imwrite(path("a.png"), image);
    cv::Mat4b transparent;
    cv::cvtColor(image, transparent, cv::COLOR_BGR2BGRA);
    cv::imwrite(path("b.png"), transparent);
    for (const char* name : {"a.png", "b.png"}) {
        EXPECT_EQ(cv::norm(load_rgb(path(name)), image, cv::NORM_INF), 0.0) << name;
    }
}

TEST_F(ModelFile, RejectsBadRgb) {
    EXPECT_THROW(load_rgb(path("none.png")), std::runtime_error);
    std::ofstream(path("text.png")) << "hỏng";
    EXPECT_THROW(load_rgb(path("text.png")), std::runtime_error);
    cv::imwrite(path("grey.png"), cv::Mat1b(20, 20, uchar{100}));
    EXPECT_THROW(load_rgb(path("grey.png")), std::runtime_error);
    cv::imwrite(path("deep.png"), cv::Mat(20, 20, CV_16UC3, cv::Scalar::all(1000)));
    EXPECT_THROW(load_rgb(path("deep.png")), std::runtime_error);
}
