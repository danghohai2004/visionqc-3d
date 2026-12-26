#include "scenes.hpp"
#include "visionqc/inspector.hpp"

#include <gtest/gtest.h>
#include <omp.h>

#include <limits>
#include <random>

using namespace visionqc;

namespace {

constexpr double kThreshold = 0.5;

const Model& model() {
    static const Model instance{
        {make_template(make_scene(0)), make_template(make_scene(5))}, 7, kThreshold};
    return instance;
}

void expect_unmeasurable(const cv::Mat3f& xyz, const std::string& reason) {
    const Inspection result = inspect(xyz, model());
    EXPECT_EQ(result.verdict, Verdict::UNMEASURABLE);
    EXPECT_EQ(result.reason, reason);
    EXPECT_FALSE(result.score_mm.has_value());
}

void dent(double& height, double u, double v) {
    if (std::hypot(u + 8, v) < 2.5) height -= 2.0;
}

}  // namespace

TEST(FindDefects, SeparatesRegionsAndSortsByPeak) {
    cv::Mat1d heat = cv::Mat1d::zeros(50, 50);
    heat(cv::Rect(5, 5, 4, 4)) = 1.0;
    heat(cv::Rect(30, 30, 10, 10)) = 2.0;
    heat(35, 36) = 3.0;
    const auto defects = find_defects(heat, kThreshold, 0.2);
    ASSERT_EQ(defects.size(), 2u);
    EXPECT_EQ(defects[0].peak, 3.0);
    EXPECT_EQ(defects[1].peak, 1.0);
    EXPECT_EQ(defects[0].row, 35);
    EXPECT_EQ(defects[0].col, 36);
    EXPECT_NEAR(defects[0].size_mm, 11.28 * 0.2, 0.01);
}

TEST(FindDefects, JoinsDiagonalNeighbours) {
    cv::Mat1d heat = cv::Mat1d::zeros(10, 10);
    heat(2, 2) = heat(3, 3) = 1.0;
    EXPECT_EQ(find_defects(heat, kThreshold, 0.2).size(), 1u);
}

TEST(Inspect, GoodPartIsOkAtAnyAngle) {
    for (const double angle : {40.0, 175.0, 290.0}) {
        const Inspection result = inspect(make_scene(angle), model());
        EXPECT_EQ(result.verdict, Verdict::OK) << angle;
        EXPECT_EQ(result.reason, "");
        EXPECT_LT(result.score_mm.value(), kThreshold) << angle;
        EXPECT_TRUE(result.defects.empty());
    }
}

TEST(Inspect, DentIsNgWithLocationAndSize) {
    const Inspection result = inspect(make_scene(0, dent), model());
    ASSERT_EQ(result.verdict, Verdict::NG);
    EXPECT_EQ(result.reason, "deviation");
    const Defect& defect = result.defects.at(0);
    EXPECT_NEAR(defect.col, kSize / 2 - 32, 10);
    EXPECT_NEAR(defect.row, kSize / 2, 10);
    EXPECT_GT(defect.size_mm, 3.0);
    EXPECT_LT(defect.size_mm, 8.0);
}

TEST(Inspect, ScoreBetweenTheLimitsNeedsReview) {
    const cv::Mat3f xyz = make_scene(0, dent);
    Model careful = model();
    careful.threshold_mm = 10;
    EXPECT_EQ(inspect(xyz, careful).verdict, Verdict::OK);

    careful.review_mm = kThreshold;
    const Inspection result = inspect(xyz, careful);
    EXPECT_EQ(result.verdict, Verdict::REVIEW);
    EXPECT_EQ(result.reason, "near_limit");
    ASSERT_FALSE(result.defects.empty());  // người xem phải biết nhìn vào đâu
    EXPECT_NEAR(result.defects[0].col, kSize / 2 - 32, 10);
    EXPECT_EQ(inspect(make_scene(40), careful).verdict, Verdict::OK);

    careful.threshold_mm = kThreshold;  // hai ngưỡng bằng nhau: không còn vùng xem
    EXPECT_EQ(inspect(xyz, careful).verdict, Verdict::NG);
}

TEST(Inspect, NgListsEveryPlaceAboveTheReviewLimit) {
    // Vết lõm nặng ở một đầu, vết nhẹ ở đầu kia.
    const cv::Mat3f xyz = make_scene(0, [](double& h, double u, double v) {
        dent(h, u, v);
        if (std::hypot(u - 9, v) < 2.5) h -= 0.8;
    });
    Model careful = model();
    const Inspection both = inspect(xyz, careful);
    ASSERT_EQ(both.defects.size(), 2u);
    careful.threshold_mm = (both.defects[0].peak + both.defects[1].peak) / 2;
    EXPECT_EQ(inspect(xyz, careful).defects.size(), 1u);
    careful.review_mm = kThreshold;
    const Inspection result = inspect(xyz, careful);
    EXPECT_EQ(result.verdict, Verdict::NG);
    EXPECT_EQ(result.reason, "deviation");
    EXPECT_EQ(result.defects.size(), 2u);
}

TEST(Inspect, RejectsAReviewLimitAboveTheThreshold) {
    Model bad = model();
    for (const double review : {kThreshold + 0.01, 0.0, -1.0,
                                std::numeric_limits<double>::quiet_NaN(),
                                std::numeric_limits<double>::infinity()}) {
        bad.review_mm = review;
        EXPECT_THROW(inspect(make_scene(), bad), std::invalid_argument) << review;
    }
}

TEST(Inspect, PartLargerThanEveryReferenceIsNg) {
    // Hai đầu vật nằm ngoài vùng của bảng tra.
    const auto longer = [](double& height, double u, double v) {
        if (std::abs(u) < 22 && std::abs(v) < 5) height = std::max(height, 5.0);
    };
    for (const double angle : {0.0, 30.0, 200.0}) {
        EXPECT_EQ(inspect(make_scene(angle, longer), model()).verdict, Verdict::NG) << angle;
    }
}

TEST(Inspect, FewPointsStillAlign) {
    // Mẩu nhỏ nhất còn được coi là vật: khớp bằng vài điểm cũng không được thành OK hay NaN.
    for (const double half : {1.1, 1.5, 3.0}) {
        const Inspection result = inspect(make_scene(0, [&](double& height, double u, double v) {
            height = std::abs(u) < half && std::abs(v) < half ? 8.0 : 0.0;
        }), model());
        EXPECT_EQ(result.verdict, Verdict::NG) << half;
        EXPECT_TRUE(std::isfinite(result.score_mm.value())) << half;
    }
}

TEST(Inspect, MissingWingIsNg) {
    const auto no_wing = [](double& height, double, double v) {
        if (v >= 5) height = 0.0;
    };
    EXPECT_EQ(inspect(make_scene(0, no_wing), model()).verdict, Verdict::NG);
}

TEST(Inspect, AbnormalSceneIsUnmeasurable) {
    expect_unmeasurable(make_scene(0, [](double& h, double, double) { h = 0; }), "no_part");
    expect_unmeasurable(
        make_scene(0, [](double& h, double u, double) { h = std::abs(u) < 10 ? 2.9 : 0; }),
        "no_part");
    expect_unmeasurable(make_scene(0, [](double& h, double u, double v) {
        if (std::abs(u) < 2 && std::abs(v - 18) < 2) h = 6;
    }), "extra_object");
    expect_unmeasurable(make_scene(0, [](double& h, double u, double v) {
        h = u > 5 && std::abs(v) < 5 ? 8 : 0;
    }), "part_out_of_view");
}

TEST(Inspect, LostPointsAreUnmeasurable) {
    for (const double share : {0.4, 0.9, 1.0}) {
        cv::Mat3f xyz = make_scene();
        std::mt19937 random(0);
        for (cv::Vec3f& p : xyz) {
            if (random() / 4294967296.0 < share) p = cv::Vec3f(0, 0, 0);
        }
        expect_unmeasurable(xyz, "missing_points");
    }
}

TEST(Inspect, LostPatchAtPartEndIsUnmeasurable) {
    cv::Mat3f xyz = make_scene();
    xyz(cv::Rect(130, 80, 35, 40)) = cv::Vec3f(0, 0, 0);
    expect_unmeasurable(xyz, "missing_points");
}

TEST(Inspect, SpeckledTrayIsNotALostPatch) {
    cv::Mat3f xyz = make_scene();
    std::mt19937 random(0);
    for (int row = 0; row < kSize; ++row) {
        for (int col = 0; col < kSize; ++col) {
            const bool near_part = row >= 60 && row < 140 && col >= 35 && col < 165;
            if (!near_part && random() / 4294967296.0 < 0.4) xyz(row, col) = {0, 0, 0};
        }
    }
    EXPECT_EQ(inspect(xyz, model()).verdict, Verdict::OK);
}

TEST(Inspect, LimitsBelongToTheProduct) {
    const cv::Mat3f split = make_scene(0, [](double& h, double u, double v) {
        if (std::abs(u + 5) < 3 && v >= 5 && v < 8) h = 0;
        if (std::abs(u + 5) < 3 && v >= 7 && v < 10) h = 5;  // khe 2 mm
    });
    cv::Mat3f holed = make_scene();
    holed(cv::Rect(55, 92, 20, 16)) = cv::Vec3f(0, 0, 0);
    expect_unmeasurable(split, "extra_object");
    expect_unmeasurable(holed, "missing_points");
    Model loose = model();
    loose.limits = {3.0, 0.5};
    EXPECT_TRUE(inspect(split, loose).score_mm.has_value());
    EXPECT_TRUE(inspect(holed, loose).score_mm.has_value());
}

TEST(Inspect, TrayRippleBesideThePartIsNotPartOfIt) {
    const cv::Mat3f xyz = make_scene(0, [](double& h, double u, double v) {
        if (std::abs(u) < 10 && v > -9 && v <= -5) h = 3;
    });
    EXPECT_EQ(inspect(xyz, model()).verdict, Verdict::NG);
    Model high = model();
    high.limits.min_height_mm = 3.5;
    EXPECT_EQ(inspect(xyz, high).verdict, Verdict::OK);
}

TEST(Inspect, FewFlyingPointsDoNotBlockInspection) {
    cv::Mat3f xyz = make_scene();
    for (int row = 20; row < 23; ++row) {
        for (int col = 20; col < 23; ++col) xyz(row, col)[2] -= 0.025f;
    }
    EXPECT_EQ(inspect(xyz, model()).verdict, Verdict::OK);
}

TEST(Inspect, RefusesModelThatCannotJudge) {
    const cv::Mat3f xyz = make_scene();
    Model bad = model();
    // NaN là trường hợp nguy hiểm: mọi phép so sánh đều sai nên lỗi nào cũng thành OK.
    for (const std::optional<double> threshold :
         {std::optional<double>{}, std::optional<double>{0.0}, std::optional<double>{-1.0},
          std::optional<double>{std::numeric_limits<double>::quiet_NaN()},
          std::optional<double>{std::numeric_limits<double>::infinity()}}) {
        bad.threshold_mm = threshold;
        EXPECT_THROW(inspect(xyz, bad), std::invalid_argument);
    }
    bad = model();
    bad.templates.clear();
    EXPECT_THROW(inspect(xyz, bad), std::invalid_argument);
    bad = model();
    bad.nearest = 0;
    EXPECT_THROW(inspect(xyz, bad), std::invalid_argument);
    for (const double limit : {0.0, std::numeric_limits<double>::quiet_NaN()}) {
        bad = model();
        bad.limits.max_missing_share = limit;
        EXPECT_THROW(inspect(xyz, bad), std::invalid_argument);
        bad = model();
        bad.limits.cluster_radius_mm = limit;
        EXPECT_THROW(inspect(xyz, bad), std::invalid_argument);
        bad = model();
        bad.limits.min_height_mm = limit;
        EXPECT_THROW(inspect(xyz, bad), std::invalid_argument);
    }
}

TEST(Inspect, ResultDoesNotDependOnThreadCount) {
    const cv::Mat3f xyz = make_scene(17, dent);
    const int threads = omp_get_max_threads(), cv_threads = cv::getNumThreads();
    omp_set_num_threads(1);
    cv::setNumThreads(1);
    const cv::Mat1d one = inspect(xyz, model()).heat;
    omp_set_num_threads(8);
    cv::setNumThreads(8);
    const cv::Mat1d many = inspect(xyz, model()).heat;
    omp_set_num_threads(threads);
    cv::setNumThreads(cv_threads);
    EXPECT_EQ(cv::norm(one, many, cv::NORM_INF), 0.0);
}

TEST(MakeTemplate, RefusesReferenceThatCannotBeMeasured) {
    // Một mẫu tham chiếu bị thủng sẽ làm sản phẩm thủng giống nó được báo OK.
    cv::Mat3f xyz = make_scene();
    xyz(cv::Rect(130, 80, 35, 40)) = cv::Vec3f(0, 0, 0);
    EXPECT_THROW(make_template(xyz), std::invalid_argument);
    EXPECT_THROW(make_template(make_scene(0, [](double& h, double, double) { h = 0; })),
                 std::invalid_argument);
}

TEST(Inspect, PartHiddenInThisViewIsOk) {
    // Ảnh quét không chứa được hai độ cao ở một pixel nên thêm thẳng vào mẫu
    // một mảng 4×4 mm nằm dưới bề mặt vật 2 mm.
    Model seen_more = model();
    for (Template& item : seen_more.templates) {
        Points points(3, item.fine.points().cols() + 81);
        points.leftCols(item.fine.points().cols()) = item.fine.points();
        for (int i = 0; i < 81; ++i) {
            points.col(points.cols() - 81 + i) << (i % 9) * 0.5 - 2, (i / 9) * 0.5 - 2, 6;
        }
        item = build_template(points, item.coarse.points(), item.pixel_mm);
    }
    const Inspection plain = inspect(make_scene(), model());
    const Inspection result = inspect(make_scene(), seen_more);
    EXPECT_EQ(result.verdict, Verdict::OK);
    EXPECT_LE(cv::norm(result.heat, plain.heat, cv::NORM_INF), 0.02);
}

TEST(Inspect, HoleWithoutReturnedPointsIsNg) {
    // Lỗ thủng làm cảm biến không trả về điểm nào: thiếu điểm cũng là thiếu vật liệu.
    cv::Mat3f xyz = make_scene();
    for (int row = 0; row < kSize; ++row) {
        for (int col = 0; col < kSize; ++col) {
            if (std::hypot(row - 100, col - 100) < 12) xyz(row, col) = cv::Vec3f();  // Ø 6 mm
        }
    }
    Model loose = model();
    loose.limits.max_missing_share = 0.35;
    const Inspection result = inspect(xyz, loose);
    ASSERT_EQ(result.verdict, Verdict::NG);
    EXPECT_LE(std::hypot(result.defects[0].row - 100, result.defects[0].col - 100), 10);
    EXPECT_TRUE(cv::checkRange(result.heat));
}

namespace {

// Sáu vật, hai hàng ba cột, mỗi ô 45×40 mm (180×160 pixel), xoay đủ hướng.
std::vector<Placed> six_parts() {
    return {{22.5, 20, 0},   {67.5, 20, 40},   {112.5, 20, 175},
            {22.5, 60, 100}, {67.5, 60, 290},  {112.5, 60, 10}};
}
constexpr int kFrameWidth = 540, kFrameHeight = 320;

std::vector<PartResult> inspect_parts(const std::vector<Placed>& parts) {
    return inspect_frame(make_frame({kFrameWidth, kFrameHeight}, parts), model());
}

}  // namespace

TEST(InspectFrame, EachPartGetsItsOwnVerdict) {
    std::vector<Placed> parts = six_parts();
    parts[1].edit = dent;
    const auto results = inspect_parts(parts);
    ASSERT_EQ(results.size(), 6u);
    for (std::size_t i = 0; i + 1 < results.size(); ++i) {
        EXPECT_LE(results[i].col, results[i + 1].col);  // từ trái sang phải
    }
    int bad = 0;
    for (const PartResult& part : results) {
        EXPECT_EQ(part.inspection.heat.size(), cv::Size(kFrameWidth, kFrameHeight));
        if (part.inspection.verdict == Verdict::OK) continue;
        ++bad;
        EXPECT_EQ(part.inspection.verdict, Verdict::NG);
        EXPECT_NEAR(part.col, 67.5 / kPitch, 12);  // tâm khối lượng lệch khỏi tâm hình
        EXPECT_NEAR(part.row, 20 / kPitch, 12);
        // vết lõm ở u = −8 mm, vật xoay 40°; vị trí tính theo pixel của cả khung
        const double angle = 40 * CV_PI / 180;
        EXPECT_NEAR(part.inspection.defects.at(0).col, (67.5 - 8 * std::cos(angle)) / kPitch, 10);
        EXPECT_NEAR(part.inspection.defects.at(0).row, (20 - 8 * std::sin(angle)) / kPitch, 10);
    }
    EXPECT_EQ(bad, 1);
}

TEST(InspectFrame, PartScoresLikeItDoesAlone) {
    const std::vector<Placed> parts = six_parts();
    for (const PartResult& part : inspect_parts(parts)) {
        double closest = 1e9, angle = 0;
        for (const Placed& p : parts) {
            const double d = std::hypot(p.x_mm / kPitch - part.col, p.y_mm / kPitch - part.row);
            if (d < closest) closest = d, angle = p.angle_deg;
        }
        const Inspection alone = inspect(make_scene(angle), model());
        EXPECT_NEAR(part.inspection.score_mm.value(), alone.score_mm.value(), 0.03) << angle;
    }
}

TEST(InspectFrame, SameImageScoresTheSameInBothModes) {
    // Camera thật nhìn theo phối cảnh, nên phép quy đổi mm → pixel phụ thuộc vào phần khay
    // được dùng. Cắt quá sát vật làm điểm đổi vài phần trăm milimét.
    const auto perspective = [](double angle, const Edit& edit) {
        cv::Mat3f xyz = make_scene(angle, edit);
        for (cv::Vec3f& p : xyz) {
            const float scale = p[2] / 0.5f;
            p[0] = (p[0] + 0.03f) * scale;  // vật lệch khỏi trục nhìn 30 mm
            p[1] *= scale;
        }
        return xyz;
    };
    const Model seen{{make_template(perspective(0, {})), make_template(perspective(5, {}))},
                     7, kThreshold};
    for (const double angle : {0.0, 40.0, 100.0, 250.0}) {
        for (const Edit& edit : {Edit{}, Edit{dent}}) {
            const cv::Mat3f xyz = perspective(angle, edit);
            const auto parts = inspect_frame(xyz, seen);
            ASSERT_EQ(parts.size(), 1u);
            EXPECT_NEAR(parts[0].inspection.score_mm.value(),
                        inspect(xyz, seen).score_mm.value(), 0.001) << angle;
        }
    }
}

TEST(InspectFrame, ResultDoesNotDependOnThreadCount) {
    std::vector<Placed> parts = six_parts();
    parts[1].edit = dent;
    const int threads = omp_get_max_threads();
    omp_set_num_threads(1);
    const auto one = inspect_parts(parts);
    omp_set_num_threads(8);
    const auto many = inspect_parts(parts);
    omp_set_num_threads(threads);
    ASSERT_EQ(one.size(), 6u);
    ASSERT_EQ(many.size(), 6u);
    for (std::size_t i = 0; i < one.size(); ++i) {
        EXPECT_EQ(one[i].inspection.score_mm, many[i].inspection.score_mm);
        EXPECT_EQ(cv::norm(one[i].inspection.heat, many[i].inspection.heat, cv::NORM_INF), 0.0);
    }
}

TEST(InspectFrame, TouchingPartsAreNeverOk) {
    std::vector<Placed> parts = six_parts();
    parts[0] = {22.5, 20, 0};
    parts[1] = {22.5 + 30, 20, 0};  // hai khối dài 30 mm chạm đầu nhau
    const auto results = inspect_parts(parts);
    ASSERT_EQ(results.size(), 5u);
    int touching = 0;
    for (const PartResult& part : results) {
        if (part.inspection.reason == "parts_touching") {
            ++touching;
            EXPECT_EQ(part.inspection.verdict, Verdict::UNMEASURABLE);
            EXPECT_NEAR(part.col, 37.5 / kPitch, 12);
        } else {
            EXPECT_EQ(part.inspection.verdict, Verdict::OK);
        }
    }
    EXPECT_EQ(touching, 1);
}

TEST(InspectFrame, FragmentDoesNotBlockTheOthers) {
    std::vector<Placed> parts = six_parts();
    parts[4].edit = [](double& h, double u, double v) {
        h = std::abs(u) < 4 && std::abs(v) < 4 ? 6 : 0;
    };
    int fragments = 0, good = 0;
    for (const PartResult& part : inspect_parts(parts)) {
        fragments += part.inspection.reason == "extra_object";
        good += part.inspection.verdict == Verdict::OK;
    }
    EXPECT_EQ(fragments, 1);
    EXPECT_EQ(good, 5);
}

TEST(InspectFrame, PartAtTheEdgeIsOutOfView) {
    std::vector<Placed> parts = six_parts();
    parts[0].x_mm = 3;  // chỉ còn hơn nửa vật trong khung
    const auto results = inspect_parts(parts);
    ASSERT_EQ(results.size(), 6u);
    EXPECT_EQ(results[0].inspection.reason, "part_out_of_view");
    for (std::size_t i = 1; i < 6; ++i) {
        EXPECT_EQ(results[i].inspection.verdict, Verdict::OK) << i;
    }
}

TEST(InspectFrame, NeighbourDoesNotCountAsMissing) {
    // Hai khối song song, khe 3 mm: vật này nằm trong hộp cắt của vật kia.
    const auto results = inspect_parts({{40, 30, 0}, {40, 44, 0}});
    ASSERT_EQ(results.size(), 2u);
    for (const PartResult& part : results) {
        EXPECT_EQ(part.inspection.verdict, Verdict::OK) << part.inspection.reason;
    }
}

TEST(InspectFrame, EmptyTrayHasNoParts) { EXPECT_TRUE(inspect_parts({}).empty()); }

TEST(InspectFrame, LostPatchThatCouldHideAPartIsReported) {
    cv::Mat3f xyz = make_frame({kFrameWidth, kFrameHeight}, {{22.5, 20, 0}, {22.5, 60, 0}});
    xyz(cv::Rect(350, 60, 120, 120)) = cv::Vec3f(0, 0, 0);
    const auto results = inspect_frame(xyz, model());
    ASSERT_EQ(results.size(), 3u);
    EXPECT_EQ(results[0].inspection.verdict, Verdict::OK);
    EXPECT_EQ(results[1].inspection.verdict, Verdict::OK);
    EXPECT_EQ(results[2].inspection.reason, "missing_points");
    EXPECT_NEAR(results[2].col, 410, 2);
    EXPECT_NEAR(results[2].row, 120, 2);
}

TEST(InspectFrame, FrameWithTooFewPointsIsNotAnEmptyTray) {
    cv::Mat3f xyz = make_frame({kFrameWidth, kFrameHeight}, six_parts());
    xyz.rowRange(0, 200) = cv::Vec3f(0, 0, 0);
    const auto results = inspect_frame(xyz, model());
    ASSERT_EQ(results.size(), 1u);
    EXPECT_EQ(results[0].inspection.reason, "missing_points");
}

TEST(InspectFrame, HoleInOnePartDoesNotStopTheOthers) {
    cv::Mat3f xyz = make_frame({kFrameWidth, kFrameHeight}, {{22.5, 20, 0}, {112.5, 60, 0}});
    xyz(cv::Rect(35, 74, 50, 14)) = cv::Vec3f(0, 0, 0);  // giữa vật thứ nhất
    const auto results = inspect_frame(xyz, model());
    ASSERT_EQ(results.size(), 2u);
    EXPECT_EQ(results[0].inspection.reason, "missing_points");
    EXPECT_EQ(results[1].inspection.verdict, Verdict::OK);
}

TEST(Inspect, WrongScaleIsUnmeasurable) {
    // Ảnh giãn 1,2 lần: cửa sổ làm mượt tính theo pixel nên không còn đúng số mm.
    const std::vector<Placed> part = {{30, 30, 0}};
    EXPECT_EQ(inspect(make_frame({240, 240}, part, kPitch), model()).verdict, Verdict::OK);
    const cv::Mat3f fine = make_frame({288, 288}, part, kPitch / 1.2);
    expect_unmeasurable(fine, "wrong_scale");
    const auto results = inspect_frame(fine, model());
    ASSERT_EQ(results.size(), 1u);
    EXPECT_EQ(results[0].inspection.reason, "wrong_scale");
    // Lệch dưới 10% thì vẫn đo.
    EXPECT_EQ(inspect(make_frame({252, 252}, part, kPitch / 1.05), model()).reason, "");
}
