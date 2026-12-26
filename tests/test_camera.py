"""Kiểm thử phần làm xấu ảnh màu như máy ảnh thật."""

import numpy as np
import pytest

from visionqc.camera import MILD, SEVERE, degrade


@pytest.fixture
def photo() -> np.ndarray:
    """Nền tối, một vật xám có vân thưa: đủ mép và đủ mặt phẳng để thấy mọi thay đổi."""
    rows, cols = np.indices((96, 96))
    grey = np.where((abs(rows - 48) < 30) & (abs(cols - 48) < 30), 120 + 20 * (cols // 8 % 2), 6)
    return np.repeat(grey[..., None], 3, axis=2).astype(np.uint8)


def test_about_half_of_the_images_stay_clean(photo) -> None:
    rng = np.random.default_rng(0)
    clean = sum(np.array_equal(degrade(photo, rng), photo) for _ in range(400))

    assert 170 < clean < 240


def test_degraded_image_still_shows_the_same_part(photo) -> None:
    """Vật không được dịch chỗ hay biến mất, nếu không vùng lỗi đánh dấu sẽ sai."""
    rng = np.random.default_rng(1)
    part = photo[..., 0] > 60
    for _ in range(200):
        image = degrade(photo, rng)
        assert image.shape == photo.shape and image.dtype == np.uint8
        seen = image.mean(axis=2) > 60
        assert (seen & part).sum() / (seen | part).sum() > 0.93


def test_same_seed_gives_the_same_image(photo) -> None:
    one, two = (
        [degrade(photo, rng) for _ in range(20)]
        for rng in (np.random.default_rng(3), np.random.default_rng(3))
    )

    assert all(np.array_equal(a, b) for a, b in zip(one, two))


def test_input_image_is_left_alone(photo) -> None:
    before = photo.copy()
    rng = np.random.default_rng(0)
    for change in [*MILD.values(), *SEVERE.values(), *[lambda image: degrade(image, rng)] * 20]:
        change(photo)

    assert np.array_equal(photo, before)


@pytest.mark.parametrize(
    "change",
    [
        pytest.param(change, id=f"{group}-{name}")
        for group, changes in (("mild", MILD), ("severe", SEVERE))
        for name, change in changes.items()
    ],
)
def test_every_condition_changes_the_image_and_is_repeatable(change, photo) -> None:
    image = change(photo)

    assert image.shape == photo.shape and image.dtype == np.uint8
    assert not np.array_equal(image, photo)
    assert np.array_equal(image, change(photo))


def test_noise_has_the_stated_strength(photo) -> None:
    flat = np.full_like(photo, 120)

    assert np.std(MILD["noise"](flat).astype(float) - 120) == pytest.approx(3, rel=0.05)
    assert np.std(SEVERE["noise"](flat).astype(float) - 120) == pytest.approx(6, rel=0.05)


def test_two_images_do_not_get_the_same_noise(photo) -> None:
    one, two = photo.copy(), photo.copy()
    two[0, 0] += 1

    first, second = (MILD["noise"](image).astype(int) - image for image in (one, two))
    assert not np.array_equal(first[5:], second[5:])


def test_there_are_twelve_mild_and_five_severe_conditions() -> None:
    assert (len(MILD), len(SEVERE)) == (12, 5)
