/* global AudioWorkletProcessor, registerProcessor */
class PcmCapture extends AudioWorkletProcessor {
  constructor() {
    super()
    this.frame = new Int16Array(640)
    this.offset = 0
    this.finished = false
    this.port.onmessage = ({ data }) => {
      if (data !== 'finish' || this.finished) return
      this.finished = true
      if (this.offset) this.send(this.frame.slice(0, this.offset))
      this.port.postMessage('finished')
    }
  }

  send(frame) { this.port.postMessage(frame.buffer, [frame.buffer]) }

  process(inputs) {
    if (this.finished) return false
    for (const value of inputs[0]?.[0] || []) {
      this.frame[this.offset++] = Math.round(Math.max(-1, Math.min(1, value)) * 32767)
      if (this.offset === this.frame.length) {
        this.send(this.frame)
        this.frame = new Int16Array(640)
        this.offset = 0
      }
    }
    return true
  }
}

registerProcessor('qihu-pcm', PcmCapture)
