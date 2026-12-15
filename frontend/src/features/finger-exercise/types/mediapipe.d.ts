declare module '@mediapipe/tasks-vision' {
  export interface NormalizedLandmark {
    x: number
    y: number
    z: number
    visibility?: number
  }

  export interface Category {
    categoryName: string
    score: number
  }

  export interface HandLandmarkerResult {
    landmarks: NormalizedLandmark[][]
    handednesses?: Category[][]
  }

  export class FilesetResolver {
    static forVisionTasks(wasmRoot: string): Promise<unknown>
  }

  export class HandLandmarker {
    static createFromOptions(
      vision: unknown,
      options: {
        baseOptions: {
          modelAssetPath: string
          delegate?: 'GPU' | 'CPU'
        }
        runningMode: 'VIDEO' | 'IMAGE'
        numHands?: number
        minHandDetectionConfidence?: number
        minHandPresenceConfidence?: number
        minTrackingConfidence?: number
      },
    ): Promise<HandLandmarker>
    detectForVideo(video: HTMLVideoElement, timestampMs: number): HandLandmarkerResult
    close(): void
  }
}
