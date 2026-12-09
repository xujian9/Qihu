import type { Account } from '../types'
import { experience } from '../api/experience'

export async function connectVideoRtc(peer: RTCPeerConnection, account: Account, id: string, signal: AbortSignal) {
  peer.addTransceiver('audio', { direction: 'recvonly' })
  peer.addTransceiver('video', { direction: 'recvonly' })
  await peer.setLocalDescription(await peer.createOffer())
  if (peer.iceGatheringState !== 'complete') {
    await new Promise<void>((resolve, reject) => {
      const done = () => {
        peer.removeEventListener('icegatheringstatechange', check)
        signal.removeEventListener('abort', done)
        if (signal.aborted) reject(signal.reason)
        else resolve()
      }
      const check = () => { if (peer.iceGatheringState === 'complete') done() }
      peer.addEventListener('icegatheringstatechange', check)
      signal.addEventListener('abort', done, { once: true })
      if (signal.aborted) done()
      else check()
    })
  }
  signal.throwIfAborted()
  const offer = peer.localDescription?.sdp
  if (!offer) throw new Error('Video offer unavailable')
  const answer = await experience.videoOffer(account, id, offer, signal)
  signal.throwIfAborted()
  await peer.setRemoteDescription(answer)
}

export function videoCaptionAt(cue: { text: string; start_ms: number; end_ms: number } | undefined, time: number) {
  const ms = time * 1000
  return cue && ms >= cue.start_ms && ms < cue.end_ms ? cue.text : ''
}
