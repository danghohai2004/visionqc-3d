// Mạng nhìn ảnh màu, và cách kết luận dùng nó. Các file trong data/ do data/make_data.py tạo.
#include "scenes.hpp"
#include "visionqc/inspector.hpp"

#include <gtest/gtest.h>
#include <opencv2/imgcodecs.hpp>
#include <opencv2/imgproc.hpp>

#include <cmath>
#include <fstream>
#include <limits>

using namespace visionqc;

namespace {

const cv::Vec3b kGrey(120, 120, 120), kRed(0, 0, 255);  // BGR

std::vector<uchar> read_bytes(const std::string& name) {
    std::ifstream file(TEST_DATA_DIR "/" + name, std::ios::binary);
    EXPECT_TRUE(file) << name;
    return {std::istreambuf_iterator<char>(file), {}};
}

// Mạng chỉ nghi ngờ pixel đỏ, đủ để biết ảnh màu đi đúng đường.
Model model(const std::string& network = "marker.onnx") {
    static const std::vector<Template> templates{make_template(make_scene(0)),
                                                 make_template(make_scene(5))};
    Model instance{templates, 7, 0.5};
    instance.appearance = Appearance{SurfaceNetwork(read_bytes(network)), 0.5, 40, 220,
                                     {kSize, kSize}, kSize};
    return instance;
}

// Vật dài 120 pixel; cộng lề 8 pixel mỗi bên thì vừa ô 144.
Model tiled(int side, const std::string& network = "marker.onnx") {
    Model instance = model(network);
    instance.appearance->tile = side;
    return instance;
}

cv::Mat3b picture(cv::Size size = {kSize, kSize}) { return cv::Mat3b(size, kGrey); }

cv::Mat3b marked(cv::Point center, cv::Size size = {kSize, kSize}) {
    cv::Mat3b image = picture(size);
    cv::circle(image, center, 6, cv::Scalar(kRed), cv::FILLED);  // đường kính 3 mm
    return image;
}

void dent(double& height, double u, double v) {
    if (std::hypot(u + 8, v) < 2.5) height -= 2.0;
}

}  // namespace

TEST(SurfaceNetwork, MatchesPytorch) {
    cv::Mat3b bgr(64, 64);
    cv::Mat1d heat(64, 64);
    for (int r = 0; r < 64; ++r) {
        for (int c = 0; c < 64; ++c) {
            bgr(r, c) = cv::Vec3b(uchar(3 * r), uchar(5 * c), uchar(r + c));
            heat(r, c) = 0.01 * (r * c % 300);  // có chỗ quá 2 mm, mức mà đầu vào bị chặn
        }
    }
    const cv::Mat expected = cv::imread(TEST_DATA_DIR "/tiny_expected.tiff", cv::IMREAD_UNCHANGED);
    ASSERT_EQ(expected.type(), CV_32FC1);
    const cv::Mat1f seen = SurfaceNetwork(read_bytes("tiny.onnx")).probability(bgr, heat);
    EXPECT_LE(cv::norm(seen, expected, cv::NORM_INF), 0.001);
}

TEST(SurfaceNetwork, AveragesItsNetworks) {
    cv::Mat3b bgr(kSize, kSize, cv::Vec3b(255, 255, 0));
    bgr(20, 30) = kRed;
    const cv::Mat1f seen =
        SurfaceNetwork(read_bytes("pair.onnx")).probability(bgr, cv::Mat1d::zeros(bgr.size()));
    const auto sigmoid = [](double x) { return 1 / (1 + std::exp(-x)); };
    EXPECT_NEAR(seen(20, 30), (sigmoid(5) + 0.5) / 2, 1e-4);
    EXPECT_NEAR(seen(30, 20), (sigmoid(-15) + 0.5) / 2, 1e-4);
}

TEST(SurfaceNetwork, RejectsGarbage) {
    EXPECT_THROW(SurfaceNetwork({}), std::invalid_argument);
    EXPECT_THROW(SurfaceNetwork({'h', 'o', 'n', 'g'}), std::invalid_argument);
    std::vector<uchar> cut = read_bytes("tiny.onnx");
    cut.resize(cut.size() / 2);
    EXPECT_THROW(SurfaceNetwork(std::move(cut)), std::invalid_argument);
}

TEST(Inspect, CleanPartIsOkWithItsSurfaceScore) {
    const Inspection result = inspect(make_scene(40), model(), picture());
    EXPECT_EQ(result.verdict, Verdict::OK);
    EXPECT_LT(result.appearance.value(), 0.01);
    EXPECT_TRUE(result.defects.empty());
}

TEST(Inspect, MarkOnThePartNeedsReview) {
    const Inspection result = inspect(make_scene(), model(), marked({68, 100}));
    EXPECT_EQ(result.verdict, Verdict::REVIEW);
    EXPECT_EQ(result.reason, "appearance");
    EXPECT_GT(result.appearance.value(), 0.9);
    ASSERT_EQ(result.defects.size(), 1u);
    const Defect& mark = result.defects[0];
    EXPECT_EQ(mark.kind, DefectKind::Appearance);
    EXPECT_NEAR(mark.col, 68, 6);
    EXPECT_NEAR(mark.row, 100, 6);
    EXPECT_NEAR(mark.size_mm, 3.0, 0.4);
    EXPECT_GT(mark.peak, 0.9);
}

// Chỗ thứ hai chỉ hơi đỏ: mạng cho khoảng 0,67, vừa quá mức cần người xem.
cv::Mat3b with_faint_mark(cv::Mat3b image) {
    cv::circle(image, {110, 100}, 6, cv::Scalar(120, 120, 200), cv::FILLED);
    return image;
}

TEST(Inspect, FaintMarkIsNotShownNextToASureOne) {
    const Inspection result = inspect(make_scene(), model(), with_faint_mark(marked({68, 100})));
    EXPECT_EQ(result.verdict, Verdict::REVIEW);
    ASSERT_EQ(result.defects.size(), 1u);
    EXPECT_NEAR(result.defects[0].col, 68, 6);
}

TEST(Inspect, FaintMarkAloneIsStillShown) {
    const Inspection result = inspect(make_scene(), model(), with_faint_mark(picture()));
    EXPECT_EQ(result.verdict, Verdict::REVIEW);
    ASSERT_EQ(result.defects.size(), 1u);
    EXPECT_NEAR(result.defects[0].col, 110, 6);
    EXPECT_NEAR(result.defects[0].peak, 0.67, 0.02);
}

TEST(RepairDeadPixels, ReplacesLonePixelsAndNothingElse) {
    cv::Mat3b image = picture({40, 40});
    cv::rectangle(image, {20, 20, 10, 10}, cv::Scalar(200, 200, 200), cv::FILLED);  // cạnh sắc nét thật
    image.col(5).setTo(cv::Scalar(kRed));  // vết xước rộng một pixel
    const cv::Mat3b clean = image.clone();
    image(10, 12) = {255, 255, 255};
    image(24, 24) = {0, 0, 0};
    image(30, 12) = image(31, 13) = {255, 255, 255};  // hai điểm chết sát nhau
    image(0, 0) = {255, 255, 255};
    EXPECT_EQ(cv::norm(repair_dead_pixels(image), clean, cv::NORM_INF), 0);
    EXPECT_EQ(cv::norm(repair_dead_pixels(clean), clean, cv::NORM_INF), 0);
}

TEST(Inspect, DeadPixelsDoNotReachTheNetwork) {
    cv::Mat3b image = picture();
    for (int i = 0; i < 40; ++i) image(85 + 7 * (i / 8), 50 + 11 * (i % 8)) = kRed;
    EXPECT_EQ(inspect(make_scene(), model(), image).verdict, Verdict::OK);
}

TEST(Inspect, MarkOnTheTrayIsIgnored) {
    const Inspection result = inspect(make_scene(), model(), marked({30, 30}));
    EXPECT_EQ(result.verdict, Verdict::OK);
    EXPECT_TRUE(result.defects.empty());
}

TEST(Inspect, NetworkNeverRejects) {
    const Inspection result =
        inspect(make_scene(), model(), cv::Mat3b(kSize, kSize, kRed));
    EXPECT_EQ(result.verdict, Verdict::REVIEW);
    EXPECT_EQ(result.reason, "appearance");
}

TEST(Inspect, DeviationWinsOverAppearance) {
    const cv::Mat3f xyz = make_scene(0, dent);
    const cv::Mat3b bgr = marked({140, 100});
    const Inspection rejected = inspect(xyz, model(), bgr);
    EXPECT_EQ(rejected.verdict, Verdict::NG);
    EXPECT_EQ(rejected.reason, "deviation");
    ASSERT_EQ(rejected.defects.size(), 2u);  // người xem phải thấy cả hai chỗ
    EXPECT_EQ(rejected.defects[0].kind, DefectKind::Shape);
    EXPECT_EQ(rejected.defects[1].kind, DefectKind::Appearance);

    Model careful = model();
    careful.threshold_mm = 10;
    careful.review_mm = 0.5;
    EXPECT_EQ(inspect(xyz, careful, bgr).reason, "near_limit");
}

TEST(Inspect, ThinScratchIsScoredLikeInPython) {
    cv::Mat3b bgr = picture();
    for (int row = 70; row <= 100; ++row) {
        for (const int col : {100, 101}) bgr(row, col)[2] = uchar(250 - 2 * (row - 70));
    }
    EXPECT_NEAR(inspect(make_scene(), model(), bgr).appearance.value(), 0.865752, 0.001);
}

TEST(Inspect, BadColourImageIsUnmeasurable) {
    for (const int level : {0, 20, 240, 255}) {  // đèn tắt, cháy sáng
        const cv::Mat3b bgr(kSize, kSize, cv::Vec3b::all(uchar(level)));
        const Inspection result = inspect(make_scene(0, dent), model(), bgr);
        EXPECT_EQ(result.verdict, Verdict::UNMEASURABLE) << level;
        EXPECT_EQ(result.reason, "bad_colour_image");
        EXPECT_FALSE(result.appearance.has_value());
    }
    // Khay tối không phải là ảnh hỏng: chỉ xét độ sáng của vật.
    cv::Mat3b dark_tray = cv::Mat3b::zeros(kSize, kSize);
    dark_tray(cv::Rect(35, 75, 130, 60)) = kGrey;
    EXPECT_EQ(inspect(make_scene(), model(), dark_tray).verdict, Verdict::OK);
}

TEST(Inspect, NetworkSeesOnlyTheTileAroundThePart) {
    // Mạng này nhìn rộng 20 pixel quanh mỗi điểm. Ô nhỏ thì nó không thấy dải đỏ bên trái vật.
    const cv::Mat3f xyz = make_scene(0);
    cv::Mat3b bgr = picture();
    bgr(cv::Rect(0, 0, 26, kSize)) = kRed;  // ô 144 bắt đầu từ cột 28
    const Model whole = model("wide.onnx"), small = tiled(144, "wide.onnx");
    const double clean = inspect(xyz, small, picture()).appearance.value();
    EXPECT_GT(inspect(xyz, whole, bgr).appearance.value(), clean + 1e-4);
    EXPECT_EQ(inspect(xyz, small, bgr).appearance.value(), clean);
}

TEST(Inspect, MarkSeenInTheTileIsReportedInImagePixels) {
    const cv::Mat3b bgr = marked({68, 100});
    const Inspection whole = inspect(make_scene(), model(), bgr);
    const Inspection small = inspect(make_scene(), tiled(144), bgr);
    EXPECT_EQ(small.verdict, Verdict::REVIEW);
    EXPECT_NEAR(small.appearance.value(), whole.appearance.value(), 1e-6);
    ASSERT_EQ(small.defects.size(), 1u);
    EXPECT_EQ(small.defects[0].row, whole.defects[0].row);
    EXPECT_EQ(small.defects[0].col, whole.defects[0].col);
}

TEST(Inspect, PartTooLongForTheTileIsSeenInTheWholeImage) {
    // Cắt mất một đầu của vật thì mạng không thấy lỗi ở đó mà vẫn báo OK.
    for (const int left : {44, 156}) {
        const Inspection result = inspect(make_scene(), tiled(96), marked({left, 100}));
        EXPECT_EQ(result.verdict, Verdict::REVIEW) << left;
        EXPECT_NEAR(result.defects.at(0).col, left, 6);
    }
}

TEST(Inspect, RefusesAnUnusableTile) {
    for (const int side : {0, -16, kSize + 16}) {
        EXPECT_THROW(inspect(make_scene(), tiled(side), picture()), std::invalid_argument) << side;
    }
}

TEST(Inspect, RefusesToGuessAboutColour) {
    const cv::Mat3f xyz = make_scene();
    EXPECT_THROW(inspect(xyz, model()), std::invalid_argument) << "thiếu ảnh";
    EXPECT_THROW(inspect(xyz, model(), picture({kSize, kSize - 1})), std::invalid_argument);
    Model other = model();
    other.appearance->image_size = {kSize + 16, kSize};
    EXPECT_THROW(inspect(xyz, other, picture()), std::invalid_argument) << "khác cỡ lúc học";
    other = model();
    other.appearance.reset();
    EXPECT_THROW(inspect(xyz, other, picture()), std::invalid_argument) << "không có mạng";
    EXPECT_THROW(inspect(xyz, model("nan.onnx"), picture()), std::runtime_error);
}

TEST(Inspect, RefusesNetworkWithUnusableLimits) {
    const cv::Mat3f xyz = make_scene();
    const double nan = std::numeric_limits<double>::quiet_NaN();
    for (const double review : {0.0, 1.0, nan}) {
        Model bad = model();
        bad.appearance->review = review;
        EXPECT_THROW(inspect(xyz, bad, picture()), std::invalid_argument) << review;
    }
    for (const auto& [low, high] : {std::pair(220.0, 40.0), {nan, 220.0}, {40.0, nan}}) {
        Model bad = model();
        bad.appearance->brightness_min = low;
        bad.appearance->brightness_max = high;
        EXPECT_THROW(inspect(xyz, bad, picture()), std::invalid_argument) << low << " " << high;
    }
}

namespace {

// Ba vật trong khung 540×200; vật giữa ở pixel (270, 100).
cv::Mat3f three_parts() {
    return make_frame({540, 200}, {{22.5, 25, 0}, {67.5, 25, 0}, {112.5, 25, 0}});
}

}  // namespace

TEST(InspectFrame, MarkOnOnePartDoesNotFlagItsNeighbour) {
    const auto parts = inspect_frame(three_parts(), model(), marked({270 - 32, 100}, {540, 200}));
    ASSERT_EQ(parts.size(), 3u);
    EXPECT_EQ(parts[0].inspection.verdict, Verdict::OK);
    EXPECT_EQ(parts[2].inspection.verdict, Verdict::OK);
    const Inspection& middle = parts[1].inspection;
    EXPECT_EQ(middle.verdict, Verdict::REVIEW);
    EXPECT_EQ(middle.reason, "appearance");
    ASSERT_EQ(middle.defects.size(), 1u);
    EXPECT_NEAR(middle.defects[0].col, 270 - 32, 6);  // vị trí theo pixel của cả khung
    EXPECT_NEAR(middle.defects[0].row, 100, 6);
}

TEST(InspectFrame, BrightnessIsJudgedPartByPart) {
    cv::Mat3b bgr = picture({540, 200});
    bgr(cv::Rect(0, 0, 180, 200)) = cv::Vec3b::all(0);
    const auto parts = inspect_frame(three_parts(), model(), bgr);
    ASSERT_EQ(parts.size(), 3u);
    EXPECT_EQ(parts[0].inspection.reason, "bad_colour_image");
    EXPECT_EQ(parts[1].inspection.verdict, Verdict::OK);
}

TEST(InspectFrame, ImageOfTheTrainingSizeIsSeenAsItIs) {
    // Vật lệch hẳn về bên phải, khay đỏ. Ô cắt mà dời theo vật thì phần ngoài ảnh bị tô màu
    // khay, và mạng thấy cạnh đầu vật nhiều màu đỏ hơn lúc học.
    const cv::Mat3f xyz = make_frame({kSize, kSize}, {{32, 25, 0}});
    cv::Mat3b bgr(kSize, kSize, kRed);
    bgr(cv::Rect(48, 60, 141, 92)) = kGrey;
    const Model wide = model("wide.onnx");
    const auto parts = inspect_frame(xyz, wide, bgr);
    ASSERT_EQ(parts.size(), 1u);
    EXPECT_GT(parts[0].inspection.appearance.value(), 0.1);
    EXPECT_EQ(parts[0].inspection.appearance, inspect(xyz, wide, bgr).appearance);
}

TEST(InspectFrame, SeesTheSameTileAsASingleImage) {
    // Vật lệch về bên phải; dải đỏ sát bên trái ô chỉ thấy được khi nhìn cả ảnh.
    const cv::Mat3f xyz = make_frame({kSize, kSize}, {{32, 25, 0}});
    cv::Mat3b bgr = picture();
    bgr(cv::Rect(0, 0, 54, kSize)) = kRed;
    const Model small = tiled(144, "wide.onnx");
    const auto parts = inspect_frame(xyz, small, bgr);
    ASSERT_EQ(parts.size(), 1u);
    EXPECT_EQ(parts[0].inspection.appearance, inspect(xyz, small, bgr).appearance);
    EXPECT_NE(parts[0].inspection.appearance, inspect(xyz, model("wide.onnx"), bgr).appearance);
}

TEST(InspectFrame, PartTooLongForTheTileIsStillInspected) {
    const auto parts = inspect_frame(three_parts(), tiled(96), marked({270 - 56, 100}, {540, 200}));
    ASSERT_EQ(parts.size(), 3u);
    EXPECT_EQ(parts[0].inspection.verdict, Verdict::OK);
    EXPECT_EQ(parts[1].inspection.reason, "appearance");
}

TEST(InspectFrame, NeighbourIsHiddenFromTheNetwork) {
    // Hai vật cách nhau 3 mm, vật bên phải đỏ rực.
    const cv::Mat3f xyz = make_frame({340, 200}, {{25, 25, 0}, {58, 25, 0}});
    cv::Mat3b bgr = picture({340, 200});
    bgr(cv::Rect(172, 80, 120, 52)) = kRed;
    const auto parts = inspect_frame(xyz, model("wide.onnx"), bgr);
    ASSERT_EQ(parts.size(), 2u);
    EXPECT_EQ(parts[0].inspection.verdict, Verdict::OK);
    EXPECT_EQ(parts[1].inspection.verdict, Verdict::REVIEW);
}

TEST(InspectFrame, FrameSmallerThanTheTrainingImageStillWorks) {
    const cv::Size size(kSize, 120);
    const cv::Mat3f xyz = make_frame(size, {{25, 15, 0}});
    const auto parts = inspect_frame(xyz, model(), marked({68, 60}, size));
    ASSERT_EQ(parts.size(), 1u);
    EXPECT_EQ(parts[0].inspection.reason, "appearance");
    EXPECT_NEAR(parts[0].inspection.defects.at(0).row, 60, 6);
}

TEST(InspectFrame, PartThatDoesNotFitTheNetworkImageIsNeverOk) {
    Model narrow = model();
    narrow.appearance->image_size = {96, 96};  // vật dài 120 pixel
    narrow.appearance->tile = 96;
    for (const PartResult& part : inspect_frame(three_parts(), narrow, picture({540, 200}))) {
        EXPECT_EQ(part.inspection.verdict, Verdict::UNMEASURABLE);
        EXPECT_EQ(part.inspection.reason, "part_out_of_view");
    }
}

TEST(InspectFrame, RefusesToGuessAboutColour) {
    EXPECT_THROW(inspect_frame(three_parts(), model()), std::invalid_argument);
    EXPECT_THROW(inspect_frame(three_parts(), model(), picture()), std::invalid_argument);
    Model plain = model();
    plain.appearance.reset();
    EXPECT_THROW(inspect_frame(three_parts(), plain, picture({540, 200})), std::invalid_argument);
}
