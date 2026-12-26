#include "visionqc/geometry.hpp"

#include <flann/flann.hpp>

#include <algorithm>
#include <array>
#include <cmath>
#include <limits>
#include <map>
#include <numeric>
#include <stdexcept>

namespace visionqc {
namespace {

constexpr std::size_t kClusterMinPoints = 8;
constexpr int kIcpIterations = 30;
constexpr double kIcpTolerance = 1e-6;
constexpr int kBeside = 8;  // số điểm kề bên được xét ở mỗi bước đi trong bảng tra
constexpr double kMaxTableCells = 5e7;  // 200 MB; sản phẩm thật cần dưới 2 triệu ô

// Fit z = ax + by + c, loại dần điểm xa: nền chiếm đa số điểm nên là đủ.
Eigen::Vector3d fit_ground(const Points& points) {
    Eigen::Vector3d plane = Eigen::Vector3d::Zero();
    std::vector<double> residual(points.cols(), 0.0);
    const auto refit = [&](const auto& is_ground) {
        Eigen::Matrix3d lhs = Eigen::Matrix3d::Zero();
        Eigen::Vector3d rhs = Eigen::Vector3d::Zero();
        for (Eigen::Index i = 0; i < points.cols(); ++i) {
            if (!is_ground(residual[i])) continue;
            const Eigen::Vector3d row(points(0, i), points(1, i), 1.0);
            lhs += row * row.transpose();
            rhs += row * points(2, i);
        }
        plane = lhs.ldlt().solve(rhs);
        for (Eigen::Index i = 0; i < points.cols(); ++i) {
            const Eigen::Vector3d row(points(0, i), points(1, i), 1.0);
            residual[i] = std::abs(points(2, i) - plane.dot(row));
        }
    };
    // Vật cao kéo lệch lần fit đầu tới cả chục mm, nên trước tiên chỉ giữ nửa số
    // điểm gần mặt phẳng nhất, chưa dùng giới hạn tính bằng mm.
    double half = 0.0;
    for (int round = 0; round < 5; ++round) {
        refit([&](double r) { return r <= half; });
        std::vector<double> sorted = residual;
        const auto middle = sorted.begin() + (sorted.size() - 1) / 2;
        std::nth_element(sorted.begin(), middle, sorted.end());
        half = *middle;
    }
    refit([&](double r) { return r <= half; });
    for (const double limit : {5.0, 2.0, 1.0, 1.0}) {
        refit([&](double r) { return r < limit; });
    }
    return plane;
}

// DBSCAN trên hình chiếu xuống nền, để thành đứng không tách vật làm đôi.
//
// Mặt nền chia thành ô có đường chéo bằng bán kính gom cụm: các điểm chung ô chắc chắn là
// hàng xóm của nhau, nên chỉ phải so từng điểm ở những ô thưa và giữa các ô cạnh nhau. Kết
// quả đúng bằng DBSCAN tìm hàng xóm của từng điểm, kể cả thứ tự cụm.
class Clustering {
public:
    Clustering(const Points& points, const std::vector<int>& raised, double radius)
        : points_(points), raised_(raised), squared_(radius * radius) {
        const double side = radius / std::sqrt(2.0);
        std::map<std::pair<double, double>, int> known;
        cell_of_.reserve(raised.size());
        for (std::size_t i = 0; i < raised.size(); ++i) {
            const std::pair key{std::floor(points(0, raised[i]) / side),
                                std::floor(points(1, raised[i]) / side)};
            const auto [place, added] = known.try_emplace(key, int(members_.size()));
            if (added) members_.emplace_back();
            members_[place->second].push_back(int(i));
            cell_of_.push_back(place->second);
        }
        around_.resize(members_.size());
        for (const auto& [key, cell] : known) {
            for (int dx = -2; dx <= 2; ++dx) {
                for (int dy = -2; dy <= 2; ++dy) {
                    const auto place = known.find({key.first + dx, key.second + dy});
                    if (place != known.end()) around_[cell].push_back(place->second);
                }
            }
        }
    }

    // Số thứ tự cụm của từng điểm, −1 là điểm nhiễu.
    std::vector<int> labels() const {
        const std::vector<char> core = core_points();
        std::vector<int> parent(members_.size());
        std::iota(parent.begin(), parent.end(), 0);
        const auto root = [&](int cell) {
            while (parent[cell] != cell) cell = parent[cell] = parent[parent[cell]];
            return cell;
        };
        for (std::size_t cell = 0; cell < members_.size(); ++cell) {
            for (const int other : around_[cell]) {
                const int here = root(int(cell)), there = root(other);
                if (here != there && touching(int(cell), other, core)) parent[there] = here;
            }
        }
        std::vector<int> label(raised_.size(), -1), cluster(members_.size(), -1);
        int count = 0;
        for (std::size_t i = 0; i < label.size(); ++i) {
            if (!core[i]) continue;
            int& number = cluster[root(cell_of_[i])];
            if (number < 0) number = count++;
            label[i] = number;
        }
        // Điểm rìa: có hàng xóm trong cụm nhưng tự nó không đủ hàng xóm để cụm lan tiếp.
        for (std::size_t i = 0; i < label.size(); ++i) {
            if (core[i]) continue;
            for (const int other : around_[cell_of_[i]]) {
                for (const int k : members_[other]) {
                    if (core[k] && near(int(i), k) && (label[i] < 0 || label[k] < label[i])) {
                        label[i] = label[k];
                    }
                }
            }
        }
        return label;
    }

private:
    bool near(int a, int b) const {
        return (points_.col(raised_[a]) - points_.col(raised_[b])).head<2>().squaredNorm() <
               squared_;
    }

    std::vector<char> core_points() const {
        std::vector<char> core(raised_.size(), 0);
        for (std::size_t i = 0; i < core.size(); ++i) {
            std::size_t found = members_[cell_of_[i]].size();
            for (const int other : around_[cell_of_[i]]) {
                if (found >= kClusterMinPoints) break;
                if (other == cell_of_[i]) continue;
                for (const int k : members_[other]) found += near(int(i), k);
            }
            core[i] = found >= kClusterMinPoints;
        }
        return core;
    }

    bool touching(int cell, int other, const std::vector<char>& core) const {
        for (const int a : members_[cell]) {
            if (!core[a]) continue;
            for (const int b : members_[other]) {
                if (core[b] && near(a, b)) return true;
            }
        }
        return false;
    }

    const Points& points_;
    const std::vector<int>& raised_;
    double squared_;
    std::vector<int> cell_of_;               // ô của từng điểm
    std::vector<std::vector<int>> members_;  // các điểm của từng ô
    std::vector<std::vector<int>> around_;   // các ô đủ gần, gồm cả chính nó
};

std::vector<std::vector<int>> cluster_raised(const Points& points, const Limits& limits) {
    std::vector<int> raised;
    for (Eigen::Index i = 0; i < points.cols(); ++i) {
        if (points(2, i) > limits.min_height_mm) raised.push_back(static_cast<int>(i));
    }
    const std::vector<int> label = Clustering(points, raised, limits.cluster_radius_mm).labels();
    std::vector<std::vector<int>> clusters;
    for (std::size_t i = 0; i < raised.size(); ++i) {
        if (label[i] < 0) continue;
        if (std::size_t(label[i]) >= clusters.size()) clusters.resize(label[i] + 1);
        clusters[label[i]].push_back(raised[i]);
    }
    std::stable_sort(clusters.begin(), clusters.end(),
                     [](const auto& a, const auto& b) { return a.size() > b.size(); });
    return clusters;
}

flann::SearchParams exact_search() {
    flann::SearchParams params(flann::FLANN_CHECKS_UNLIMITED);
    params.sorted = false;
    params.cores = 1;  // song song hoá nằm ở inspector.cpp
    return params;
}

// FLANN chỉ đọc dữ liệu nhưng nhận con trỏ không const; Eigen 3×N theo cột trùng
// bố cục với ma trận N×3 theo hàng.
flann::Matrix<double> view(const Points& points) {
    return {const_cast<double*>(points.data()), std::size_t(points.cols()), 3};
}

// Giữ điểm gần nhất trong số các điểm gần hơn một giới hạn cho trước.
class Closest final : public flann::ResultSet<double> {
public:
    explicit Closest(double squared_limit) : squared_(squared_limit) {}

    bool full() const override { return true; }
    void addPoint(double squared, std::size_t index) override {
        if (squared >= squared_) return;
        squared_ = squared;
        index_ = int(index);
    }
    double worstDist() const override { return squared_; }
    int index() const { return index_; }

private:
    double squared_;
    int index_ = -1;
};

}  // namespace

cv::Mat1b Scene::mask(const std::vector<int>& index) const {
    cv::Mat1b out(valid.size(), uchar{0});
    for (const int i : index) out(pixels[i]) = 255;
    return out;
}

struct NearestNeighbor::Tree {
    explicit Tree(Points cloud) : points(std::move(cloud)), index(view(points), {}) {
        index.buildIndex();
    }

    Points points;
    flann::KDTreeSingleIndex<flann::L2_Simple<double>> index;
};

NearestNeighbor::NearestNeighbor(Points points) {
    if (points.cols() == 0) throw std::invalid_argument("Đám mây điểm rỗng");
    tree_ = std::make_shared<const Tree>(std::move(points));
}

const Points& NearestNeighbor::points() const { return tree_->points; }

NearestNeighbor::Matches NearestNeighbor::nearest(const Points& queries, double limit) const {
    const std::size_t count = queries.cols();
    Matches out{std::vector<int>(count), std::vector<double>(count)};
    const flann::SearchParams search = exact_search();
    for (std::size_t i = 0; i < count; ++i) {
        Closest closest(limit * limit);
        tree_->index.findNeighbors(closest, queries.col(Eigen::Index(i)).data(), search);
        out.index[i] = closest.index();
        out.squared[i] = closest.index() < 0 ? std::numeric_limits<double>::infinity()
                                             : closest.worstDist();
    }
    return out;
}

std::vector<int> NearestNeighbor::beside(int count) const {
    const std::size_t total = points().cols();
    std::vector<std::vector<int>> found;
    std::vector<std::vector<double>> squared;
    // Lấy dư một điểm, vì điểm gần nhất của mỗi điểm là chính nó.
    tree_->index.knnSearch(view(points()), found, squared,
                           std::min(std::size_t(count) + 1, total), exact_search());
    std::vector<int> out;
    out.reserve(total * count);
    for (std::size_t i = 0; i < total; ++i) {
        found[i].erase(std::remove(found[i].begin(), found[i].end(), int(i)), found[i].end());
        found[i].resize(count, int(i));
        out.insert(out.end(), found[i].begin(), found[i].end());
    }
    return out;
}

NearestTable::NearestTable(const NearestNeighbor& cloud, double cell_mm, double reach_mm)
    : cloud_(cloud), cell_(cell_mm) {
    const Eigen::Vector3d low = points().rowwise().minCoeff().array() - reach_mm;
    const Eigen::Vector3d high = points().rowwise().maxCoeff().array() + reach_mm;
    const Eigen::Array3d count = ((high - low) / cell_).array().floor() + 1;
    if (!(count.prod() <= kMaxTableCells)) {  // cả NaN và vô cùng
        throw std::invalid_argument("Đám mây điểm quá rộng để lập bảng tra");
    }
    origin_ = low;
    size_ = count.cast<int>();
    std::vector<int> cells;
    cells.reserve(std::size_t(size_.prod()));
    // Điểm hỏi cách đám mây tới `reach` thì tâm ô của nó cách thêm tối đa nửa đường chéo.
    const double limit = reach_mm + cell_ * std::sqrt(3.0) / 2 + 1e-9;
    Points centers(3, size_.x());
    for (int z = 0; z < size_.z(); ++z) {
        for (int y = 0; y < size_.y(); ++y) {
            for (int x = 0; x < size_.x(); ++x) {
                centers.col(x) = origin_ + Eigen::Vector3d(x + 0.5, y + 0.5, z + 0.5) * cell_;
            }
            const std::vector<int> row = cloud_.nearest(centers, limit).index;
            cells.insert(cells.end(), row.begin(), row.end());
        }
    }
    cells_ = std::make_shared<const std::vector<int>>(std::move(cells));
    beside_ = std::make_shared<const std::vector<int>>(cloud_.beside(kBeside));
}

NearestNeighbor::Matches NearestTable::nearest(const Points& queries, double limit) const {
    const std::size_t count = queries.cols();
    NearestNeighbor::Matches out{
        std::vector<int>(count, -1),
        std::vector<double>(count, std::numeric_limits<double>::infinity())};
    for (std::size_t i = 0; i < count; ++i) {
        const Eigen::Vector3d query = queries.col(Eigen::Index(i));
        const Eigen::Array3d cell = ((query - origin_) / cell_).array().floor();
        // So trước khi đổi sang số nguyên: tọa độ quá lớn hoặc NaN không đổi được.
        if (!(cell >= 0.0 && cell < size_.cast<double>()).all()) continue;
        const Eigen::Array3i at = cell.cast<int>();
        int index =
            (*cells_)[(std::size_t(at.z()) * size_.y() + at.y()) * size_.x() + at.x()];
        if (index < 0) continue;
        double squared = (query - points().col(index)).squaredNorm();
        for (int from = -1; from != index;) {
            from = index;
            const int* beside = beside_->data() + std::size_t(from) * kBeside;
            for (int k = 0; k < kBeside; ++k) {
                const double other = (query - points().col(beside[k])).squaredNorm();
                if (other >= squared) continue;
                squared = other;
                index = beside[k];
            }
        }
        if (squared >= limit * limit) continue;
        out.index[i] = index;
        out.squared[i] = squared;
    }
    return out;
}

Scene read_scene(const cv::Mat3f& xyz_m, const Limits& limits) {
    Scene scene;
    scene.valid = cv::Mat1b(xyz_m.size(), uchar{0});
    for (int row = 0; row < xyz_m.rows; ++row) {
        for (int col = 0; col < xyz_m.cols; ++col) {
            const cv::Vec3f& p = xyz_m(row, col);
            const bool finite =
                std::isfinite(p[0]) && std::isfinite(p[1]) && std::isfinite(p[2]);
            if (!finite || (p[0] == 0 && p[1] == 0 && p[2] == 0)) continue;
            scene.valid(row, col) = 255;
            scene.pixels.emplace_back(col, row);
        }
    }
    scene.points.resize(3, static_cast<Eigen::Index>(scene.pixels.size()));
    if (scene.pixels.size() < 3) return scene;
    for (std::size_t i = 0; i < scene.pixels.size(); ++i) {
        const cv::Vec3f& p = xyz_m(scene.pixels[i]);
        scene.points.col(i) = Eigen::Vector3d(p[0], p[1], p[2]) * 1000.0;
    }

    const Eigen::Vector3d plane = fit_ground(scene.points);
    const double scale = std::sqrt(plane.x() * plane.x() + plane.y() * plane.y() + 1.0);
    const Eigen::Vector3d normal = Eigen::Vector3d(plane.x(), plane.y(), -1.0) / scale;
    const Eigen::Vector3d x_axis = Eigen::Vector3d::UnitY().cross(normal).normalized();
    Eigen::Matrix3d axes;
    axes << x_axis.transpose(), normal.cross(x_axis).transpose(), normal.transpose();
    scene.points = axes * scene.points;
    scene.points.row(2).array() += plane.z() / scale;
    scene.clusters = cluster_raised(scene.points, limits);
    return scene;
}

Points select(const Points& points, const std::vector<int>& index) {
    Points out(3, static_cast<Eigen::Index>(index.size()));
    for (std::size_t i = 0; i < index.size(); ++i) out.col(i) = points.col(index[i]);
    return out;
}

Points transform(const Eigen::Matrix4d& pose, const Points& points) {
    return (pose.topLeftCorner<3, 3>() * points).colwise() + pose.topRightCorner<3, 1>();
}

Points downsample(const Points& points, double voxel) {
    if (points.cols() == 0) return points;
    const Eigen::Vector3d origin = points.rowwise().minCoeff().array() - voxel / 2;
    std::map<std::array<int, 3>, std::pair<Eigen::Vector3d, int>> cells;
    for (Eigen::Index i = 0; i < points.cols(); ++i) {
        const Eigen::Vector3d cell = ((points.col(i) - origin) / voxel).array().floor();
        auto& [sum, count] =
            cells.try_emplace({int(cell.x()), int(cell.y()), int(cell.z())},
                              Eigen::Vector3d::Zero(), 0).first->second;
        sum += points.col(i);
        ++count;
    }
    Points out(3, static_cast<Eigen::Index>(cells.size()));
    Eigen::Index next = 0;
    for (const auto& [key, cell] : cells) out.col(next++) = cell.first / cell.second;
    return out;
}

Eigen::Matrix4d icp(const Points& source, const NearestTable& target, double radius,
                    const Eigen::Matrix4d& initial) {
    Eigen::Matrix4d pose = initial;
    Points moved = transform(pose, source);
    Points from(3, source.cols()), to(3, source.cols());
    double fitness = 0, rmse = 0;
    // Ghép mỗi điểm nguồn với điểm đích gần nhất trong bán kính cho phép.
    const auto match = [&]() -> Eigen::Index {
        const NearestNeighbor::Matches found = target.nearest(moved, radius);
        Eigen::Index count = 0;
        double error = 0;
        for (Eigen::Index i = 0; i < moved.cols(); ++i) {
            if (found.index[i] < 0) continue;  // không có điểm nào trong bán kính
            from.col(count) = moved.col(i);
            to.col(count++) = target.points().col(found.index[i]);
            error += found.squared[i];
        }
        fitness = double(count) / double(source.cols());
        rmse = count ? std::sqrt(error / double(count)) : 0.0;
        return count;
    };
    Eigen::Index count = match();
    for (int i = 0; i < kIcpIterations && count > 0; ++i) {
        const double fitness_before = fitness, rmse_before = rmse;
        const Eigen::Matrix4d update =
            Eigen::umeyama(from.leftCols(count), to.leftCols(count), false);
        pose = update * pose;
        moved = transform(update, moved);
        count = match();
        if (std::abs(fitness_before - fitness) < kIcpTolerance &&
            std::abs(rmse_before - rmse) < kIcpTolerance) {
            break;
        }
    }
    return pose;
}

}  // namespace visionqc
