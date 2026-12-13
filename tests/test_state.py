"""Tests for DeviceState cleanup and safety logic."""

from unittest.mock import MagicMock, patch

import usb.util

from mcusb._state import DeviceState


def test_add_claim():
    state = DeviceState()
    dev = MagicMock()
    state.add_claim("1:2", dev, 0, had_kernel_driver=False)
    assert "1:2" in state.claimed
    assert len(state.claimed["1:2"]) == 1


def test_add_claim_prevents_duplicates():
    state = DeviceState()
    dev = MagicMock()
    state.add_claim("1:2", dev, 0, had_kernel_driver=False)
    state.add_claim("1:2", dev, 0, had_kernel_driver=True)  # duplicate
    assert len(state.claimed["1:2"]) == 1


def test_remove_claim():
    state = DeviceState()
    dev = MagicMock()
    state.add_claim("1:2", dev, 0, had_kernel_driver=True)
    claim = state.remove_claim("1:2", 0)
    assert claim is not None
    assert claim.had_kernel_driver is True
    assert "1:2" not in state.claimed


def test_remove_claim_not_found():
    state = DeviceState()
    assert state.remove_claim("1:2", 0) is None


def test_cleanup_sync_releases_and_reattaches():
    state = DeviceState()
    dev = MagicMock()
    state.add_claim("1:2", dev, 0, had_kernel_driver=True)
    state.add_claim("1:2", dev, 1, had_kernel_driver=False)

    state.cleanup_sync()

    assert dev.method_calls  # verify some cleanup happened
    assert len(state.claimed) == 0


def test_cleanup_sync_continues_on_release_failure():
    """Even if release fails, reattach should still be attempted (C3 fix)."""
    state = DeviceState()
    dev = MagicMock()
    state.add_claim("1:2", dev, 0, had_kernel_driver=True)

    with patch.object(usb.util, "release_interface", side_effect=Exception("release failed")):
        state.cleanup_sync()

    # Driver reattach should still be attempted despite release failure
    dev.attach_kernel_driver.assert_called_with(0)
    assert len(state.claimed) == 0


async def test_cleanup_async_releases_and_reattaches():
    state = DeviceState()
    dev = MagicMock()
    state.add_claim("1:2", dev, 0, had_kernel_driver=True)

    await state.cleanup()

    assert len(state.claimed) == 0


async def test_cleanup_async_continues_on_failure():
    """Async cleanup should attempt reattach even if release fails."""
    state = DeviceState()
    dev = MagicMock()
    state.add_claim("1:2", dev, 0, had_kernel_driver=True)
    state.add_claim("1:3", dev, 0, had_kernel_driver=False)

    with patch.object(usb.util, "release_interface", side_effect=Exception("fail")):
        await state.cleanup()

    # Should still attempt reattach for "1:2" (had kernel driver)
    dev.attach_kernel_driver.assert_called_with(0)
    assert len(state.claimed) == 0
