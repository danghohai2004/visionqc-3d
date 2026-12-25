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
    for (const std::string method : {"", "method: 3\n"}) {  // 3: chưa dùng bảng tra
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
    save_model(path("m.yml"), {{make_template(make_scene())}, 7, 0.5});
    std::ifstream in(path("m.yml"));
    std::string text((std::istreambuf_iterator<char>(in)), {});
    const std::size_t start = text.find("data: [ ") + 8;
    text.replace(start, text.find(',', start) - start, "1.0e+9");
    std::ofstream(path("bad.yml")) << text;
    EXPECT_THROW(load_model(path("bad.yml")), std::runtime_error);
}

TEST_F(ModelFile, RejectsReferenceWithoutItsScale) {
    // Thiếu số này thì ảnh nào cũng bị coi là sai cỡ mà không ai biết lỗi ở mô hình.
    for (const double pixel_mm : {0.0, -0.2, std::nan("")}) {
        Model model{{make_template(make_scene())}, 7, 0.5};
        model.templates[0].pixel_mm = pixel_mm;
        EXPECT_THROW(save_model(path("m.yml"), model), std::runtime_error) << pixel_mm;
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
