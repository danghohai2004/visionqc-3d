#include "scenes.hpp"
#include "visionqc/geometry.hpp"

#include <gtest/gtest.h>
#include <omp.h>

#include <algorithm>
#include <cmath>
#include <limits>
#include <map>
#include <random>
#include <stdexcept>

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

TEST(ReadScene, ClustersDoNotDependOnThreadCount) {
    std::vector<Placed> parts;
    for (int i = 0; i < 6; ++i) parts.push_back({22.5 + i % 3 * 45, 20.0 + i / 3 * 40, i * 35.0});
    cv::Mat3f xyz = make_frame({540, 320}, parts);
    std::mt19937 rng(0);  // điểm bay và chỗ mất điểm rải rác, để có điểm rìa và cụm nhỏ
    for (cv::Vec3f& point : xyz) {
        const auto draw = rng() % 100;
        if (draw < 3) point[2] -= 0.006f;
        if (draw > 96) point = {};
    }
    const int threads = omp_get_max_threads();
    omp_set_num_threads(1);
    const Scene one = read_scene(xyz);
    omp_set_num_threads(8);
    const Scene many = read_scene(xyz);
    omp_set_num_threads(threads);
    EXPECT_GE(one.clusters.size(), 6u);
    EXPECT_EQ(one.clusters, many.clusters);  // cùng cụm, cùng thứ tự điểm
}

TEST(ReadScene, ClustersMatchThePointByPointDefinition) {
    // Nhiều mức thưa khác nhau, để có đủ điểm lõi, điểm rìa và điểm nhiễu.
    for (const unsigned lost_percent : {60u, 80u, 88u}) {
        cv::Mat3f xyz = make_scene(25);
        std::mt19937 rng(lost_percent);
        for (cv::Vec3f& point : xyz) {
            if (rng() % 100 < lost_percent) point = {};
        }
        Limits limits;
        limits.max_missing_share = 1.0;
        const Scene scene = read_scene(xyz, limits);

        std::vector<int> raised;
        for (int i = 0; i < scene.points.cols(); ++i) {
            if (scene.points(2, i) > limits.min_height_mm) raised.push_back(i);
        }
        const auto around = [&](int i) {
            std::vector<int> found;
            for (const int k : raised) {
                const auto gap = (scene.points.col(i) - scene.points.col(k)).head<2>();
                if (gap.squaredNorm() < 1.0) found.push_back(k);  // bán kính 1 mm
            }
            return found;
        };
        std::map<int, int> owner;
        int count = 0;
        for (const int seed : raised) {
            if (owner.count(seed) || around(seed).size() < 8) continue;
            const int number = count++;
            for (std::vector<int> todo{seed}; !todo.empty();) {
                const int i = todo.back();
                todo.pop_back();
                if (!owner.emplace(i, number).second) continue;
                const std::vector<int> found = around(i);
                if (found.size() >= 8) todo.insert(todo.end(), found.begin(), found.end());
            }
        }
        std::vector<std::vector<int>> expected(count);
        for (const auto& [i, number] : owner) expected[number].push_back(i);
        std::stable_sort(expected.begin(), expected.end(),
                         [](const auto& a, const auto& b) { return a.size() > b.size(); });
        EXPECT_EQ(scene.clusters, expected) << lost_percent;
        if (lost_percent == 88) {  // cảnh thử phải thật sự có điểm nhiễu và nhiều cụm
            EXPECT_LT(owner.size(), raised.size());
            EXPECT_GT(count, 3);
        }
    }
}

TEST(ReadScene, PointBetweenTwoPartsBelongsToTheFirst) {
    // Hai tấm cách nhau 1,75 mm. Giữa khe, ngang mép dưới, có một điểm cao cách mỗi tấm dưới
    // 1 mm: nó có quá ít hàng xóm để nối hai tấm, và phải về cụm được tìm ra trước.
    cv::Mat3f xyz = make_scene(0, [](double& h, double u, double v) {
        h = std::abs(v) < 5 && (std::abs(u + 7.5) < 7 || std::abs(u - 8) < 7.1) ? 8.0 : 0.0;
    });
    const int row = kSize / 2 + 19, col = kSize / 2;
    xyz(row, col) += cv::Vec3f(0.0001f, 0, -0.008f);

    const Scene scene = read_scene(xyz);

    ASSERT_EQ(scene.clusters.size(), 2u);
    int owner = -1;
    for (int k : {0, 1}) {
        if (scene.mask(scene.clusters[k])(row, col)) owner = k;
    }
    ASSERT_GE(owner, 0);
    // Cụm được tìm ra trước là cụm có pixel đầu tiên theo hàng, tức là tấm bên trái.
    EXPECT_TRUE(scene.mask(scene.clusters[owner])(kSize / 2, kSize / 2 - 30));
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
        icp(source, NearestTable(NearestNeighbor(target), 0.5, 1.0), 1.0,
            Eigen::Matrix4d::Identity());
    // Mặt phẳng đều là ca khó nhất của bảng tra: ghép sai thì mọi điểm sai về cùng một phía.
    EXPECT_LT((transform(found, source) - target).colwise().norm().maxCoeff(), 0.05);
}

TEST(NearestTable, FindsAPointAlmostAsCloseAsTheNearest) {
    std::srand(0);
    const NearestNeighbor cloud(Points::Random(3, 2000) * 10.0);
    const double cell = 0.5, diagonal = cell * std::sqrt(3.0);
    const NearestTable table(cloud, cell, 3.0);
    const Points queries = Points::Random(3, 3000) * 14.0;  // nhiều điểm nằm ngoài đám mây
    const auto exact = cloud.nearest(queries);
    for (const double limit : {0.5, 1.0, 3.0}) {
        const auto found = table.nearest(queries, limit);
        int matched = 0;
        for (std::size_t i = 0; i < exact.index.size(); ++i) {
            const double best = std::sqrt(exact.squared[i]);
            if (found.index[i] < 0) {
                EXPECT_GE(best + diagonal, limit);  // không bỏ điểm nào chắc chắn đủ gần
                EXPECT_TRUE(std::isinf(found.squared[i]));
                continue;
            }
            ++matched;
            const Eigen::Vector3d point = cloud.points().col(found.index[i]);
            EXPECT_EQ(found.squared[i], (queries.col(Eigen::Index(i)) - point).squaredNorm());
            EXPECT_LT(found.squared[i], limit * limit);
            EXPECT_LE(std::sqrt(found.squared[i]), best + diagonal + 1e-9);
        }
        EXPECT_GT(matched, 0);
        EXPECT_LT(matched, 3000);
    }
}

TEST(NearestTable, AgreesWithTheExactSearchNearARealSurface) {
    // Lưới điểm như bề mặt sản phẩm, dời đủ mọi hướng so với các ô của bảng.
    const Points part = [] {
        const Scene scene = read_scene(make_scene());
        return downsample(select(scene.points, scene.clusters.at(0)), 0.5);
    }();
    const NearestNeighbor cloud(part);
    const NearestTable table(cloud, 0.5, 1.0);
    std::size_t wrong = 0, total = 0;
    for (int step = 0; step < 20; ++step) {
        Points queries = part;
        queries.colwise() += Eigen::Vector3d(0.043 * step, -0.031 * step, 0.017 * step);
        const auto exact = cloud.nearest(queries, 1.0), found = table.nearest(queries, 1.0);
        for (std::size_t i = 0; i < exact.index.size(); ++i) {
            total += exact.index[i] >= 0;
            wrong += exact.squared[i] < found.squared[i];  // hoà nhau thì điểm nào cũng được
        }
    }
    EXPECT_GT(total, 20000u);
    EXPECT_LT(double(wrong) / double(total), 0.02);
}

TEST(NearestTable, WorksOnATinyCloud) {  // ít điểm hơn số điểm kề bên cần nhớ
    Points points = Points::Zero(3, 2);
    points(0, 1) = 1.0;
    const NearestTable table{NearestNeighbor(points), 0.5, 1.0};
    const auto found = table.nearest(points, 1.0);
    EXPECT_EQ(found.index, (std::vector<int>{0, 1}));
}

TEST(NearestTable, PointsOutsideTheGridHaveNoMatch) {
    // Sản phẩm to hơn mẫu tham chiếu có điểm nằm ngoài bảng: không được đọc ra ngoài mảng.
    const NearestTable table(NearestNeighbor(Points::Random(3, 100) * 5.0), 0.5, 1.0);
    const double nan = std::numeric_limits<double>::quiet_NaN();
    const double infinity = std::numeric_limits<double>::infinity();
    const std::vector<double> far{-7, 7, -1e9, 1e9, 1e300, -infinity, infinity, nan};
    for (int axis = 0; axis < 3; ++axis) {
        Points queries = Points::Zero(3, Eigen::Index(far.size()));
        for (std::size_t i = 0; i < far.size(); ++i) queries(axis, Eigen::Index(i)) = far[i];
        for (const int index : table.nearest(queries, 1.0).index) EXPECT_EQ(index, -1);
    }
}

TEST(NearestTable, RefusesACloudTooWideToTabulate) {
    Points points = Points::Zero(3, 2);
    for (const double far : {1e6, 1e300, std::numeric_limits<double>::infinity()}) {
        points(0, 1) = far;
        EXPECT_THROW(NearestTable(NearestNeighbor(points), 0.5, 1.0), std::invalid_argument)
            << far;
    }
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
