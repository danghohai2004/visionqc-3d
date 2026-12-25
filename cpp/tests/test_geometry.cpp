#include "scenes.hpp"
#include "visionqc/geometry.hpp"

#include <gtest/gtest.h>

#include <limits>

using namespace visionqc;

TEST(ReadScene, MeasuresHeightAboveTiltedGround) {
    const Scene scene = read_scene(make_scene());
    ASSERT_EQ(scene.points.cols(), kSize * kSize);
    const int center = kSize / 2 * kSize + kSize / 2;
    EXPECT_EQ(scene.pixels[center], cv::Point(kSize / 2, kSize / 2));
    EXPECT_NEAR(scene.points(2, center), 8.0, 0.1);
    EXPECT_NEAR(scene.points(2, 0), 0.0, 0.1);
}

TEST(ReadScene, TallPartDoesNotLiftTheGround) {
    const Scene scene = read_scene(make_scene(0, [](double& height, double u, double v) {
        if (std::abs(u) < 11 && std::abs(v + 4) < 11) height = 40.0;
    }));

    EXPECT_LT(scene.points.row(2).head(kSize).cwiseAbs().maxCoeff(), 0.1);  // mặt khay
    EXPECT_NEAR(scene.points.row(2).maxCoeff(), 40.0, 0.3);
}

TEST(ReadScene, ListsClustersLargestFirst) {
    const Scene scene = read_scene(make_scene(0, [](double& h, double u, double v) {
        if (std::abs(u - 20) < 1 && std::abs(v - 20) < 1) h = 5.0;
    }));
    ASSERT_EQ(scene.clusters.size(), 2u);
    EXPECT_GT(scene.clusters[0].size(), scene.clusters[1].size());
    EXPECT_TRUE(scene.mask(scene.clusters[1])(kSize / 2 + 80, kSize / 2 + 80));
}

TEST(ReadScene, EmptyTrayHasNoClusters) {
    EXPECT_TRUE(read_scene(make_scene(0, [](double& h, double, double) { h = 0; })).clusters.empty());
}

TEST(ReadScene, SkipsZeroAndNonFinitePoints) {
    cv::Mat3f xyz = make_scene();
    xyz(0, 0) = cv::Vec3f(0, 0, 0);
    xyz(0, 1)[2] = std::numeric_limits<float>::quiet_NaN();
    xyz(0, 2)[0] = std::numeric_limits<float>::infinity();
    const Scene scene = read_scene(xyz);
    EXPECT_EQ(scene.points.cols(), kSize * kSize - 3);
    EXPECT_FALSE(scene.valid(0, 0) || scene.valid(0, 1) || scene.valid(0, 2));
    EXPECT_TRUE(scene.points.allFinite());
}

TEST(Downsample, AveragesPointsInEachVoxel) {
    Points points(3, 3);
    points.col(0) << 0, 0, 0;
    points.col(1) << 0.2, 0, 0;
    points.col(2) << 5, 0, 0;
    const Points out = downsample(points, 1.0);
    ASSERT_EQ(out.cols(), 2);
    EXPECT_NEAR(out.row(0).minCoeff(), 0.1, 1e-12);
    EXPECT_NEAR(out.row(0).maxCoeff(), 5.0, 1e-12);
}

TEST(Icp, RecoversKnownMotion) {
    const Scene scene = read_scene(make_scene());
    const Points target = downsample(select(scene.points, scene.clusters.at(0)), 0.5);
    // Mọi điểm dịch dưới 0,18 mm (nửa khoảng cách điểm nhỏ nhất) nên ghép cặp là duy nhất.
    Eigen::Matrix4d motion = Eigen::Matrix4d::Identity();
    motion.topLeftCorner<3, 3>() =
        Eigen::AngleAxisd(0.002, Eigen::Vector3d::UnitZ()).toRotationMatrix();
    motion.topRightCorner<3, 1>() << 0.03, -0.02, 0.02;
    const Points source = transform(motion.inverse(), target);
    ASSERT_LT((source - target).colwise().norm().maxCoeff(), 0.18);
    const Eigen::Matrix4d found =
        icp(source, NearestNeighbor(target), 1.0, Eigen::Matrix4d::Identity());
    EXPECT_LT((transform(found, source) - target).colwise().norm().maxCoeff(), 0.01);
}

TEST(NearestNeighbor, DistanceLimitOnlyDropsFarPoints) {
    std::srand(0);
    const NearestNeighbor cloud(Points::Random(3, 2000) * 10.0);
    const Points queries = Points::Random(3, 3000) * 14.0;  // nhiều điểm nằm ngoài đám mây
    const auto all = cloud.nearest(queries);
    for (const double limit : {0.5, 1.0, 3.0}) {
        const auto near = cloud.nearest(queries, limit);
        int kept = 0;
        for (std::size_t i = 0; i < all.index.size(); ++i) {
            if (all.squared[i] < limit * limit) {
                ++kept;
                EXPECT_EQ(near.index[i], all.index[i]);
                EXPECT_EQ(near.squared[i], all.squared[i]);
            } else {
                EXPECT_EQ(near.index[i], -1);
                EXPECT_TRUE(std::isinf(near.squared[i]));
            }
        }
        EXPECT_GT(kept, 0);
        EXPECT_LT(kept, 3000);
    }
}
