import { afterEach, describe, expect, it, vi } from 'vitest'
import { useCameraCapture } from './cameraCapture'

afterEach(() => {
  vi.restoreAllMocks()
})

describe('useCameraCapture', () => {
  it('opens camera explicitly, releases tracks on stop, and handles disconnect', async () => {
    const stopTrack = vi.fn()
    const track: { stop: typeof stopTrack; onended: (() => void) | null } = { stop: stopTrack, onended: null }
    const fakeStream = { getTracks: () => [track] } as unknown as MediaStream
    const getUserMedia = vi.fn().mockResolvedValue(fakeStream)
    Object.defineProperty(globalThis, 'navigator', {
      configurable: true,
      value: { mediaDevices: { getUserMedia } },
    })

    const cam = useCameraCapture()
    expect(cam.supported).toBe(true)
    expect(cam.state.value).toBe('idle')

    const ok = await cam.start()
    expect(ok).toBe(true)
    expect(cam.state.value).toBe('live')
    expect(getUserMedia).toHaveBeenCalledWith(expect.objectContaining({ audio: false }))

    // Simulate physical unplug / OS permission revocation
    track.onended?.()
    expect(cam.state.value).toBe('idle')
    expect(stopTrack).toHaveBeenCalledTimes(1)
    expect(cam.error.value).toContain('摄像头已断开')
  })

  it('reports permission denial cleanly without leaving camera active', async () => {
    const denied = new DOMException('Denied', 'NotAllowedError')
    Object.defineProperty(globalThis, 'navigator', {
      configurable: true,
      value: { mediaDevices: { getUserMedia: vi.fn().mockRejectedValue(denied) } },
    })

    const cam = useCameraCapture()
    const ok = await cam.start()
    expect(ok).toBe(false)
    expect(cam.state.value).toBe('idle')
    expect(cam.error.value).toContain('未获得摄像头权限')
  })
})
