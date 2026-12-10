// 音频播放模块（纯 PCM 下行：服务端直接下发 16bit 小端裸流）
import BlockingQueue from '../../utils/blocking-queue.js?v=0207';
import { log } from '../../utils/logger.js?v=0207';
import { createStreamingContext } from './stream-context.js?v=0207';

// 音频播放器类
export class AudioPlayer {
    constructor() {
        // 音频参数
        this.SAMPLE_RATE = 16000;           // 采集/上行采样率，也是 AudioContext 速率
        this.DOWNLINK_SAMPLE_RATE = 16000;  // 下行采样率，以服务端 hello 回显为准
        this.CHANNELS = 1;
        this.MIN_AUDIO_DURATION = 0.12;

        // 状态
        this.audioContext = null;
        this.streamingContext = null;
        this.queue = new BlockingQueue();
        this.isPlaying = false;
    }

    // 获取或创建AudioContext
    getAudioContext() {
        if (!this.audioContext) {
            this.audioContext = new (window.AudioContext || window.webkitAudioContext)({
                sampleRate: this.SAMPLE_RATE,
                latencyHint: 'interactive'
            });
            log('创建音频上下文，采样率: ' + this.SAMPLE_RATE + 'Hz', 'debug');
        }
        return this.audioContext;
    }

    // 按服务端回显更新下行采样率（裸 PCM 没有容器头，只能听服务端的）
    setDownlinkSampleRate(rate) {
        if (!rate || rate === this.DOWNLINK_SAMPLE_RATE) return;
        this.DOWNLINK_SAMPLE_RATE = rate;
        if (this.streamingContext) {
            this.streamingContext.sampleRate = rate;
        }
        log(`下行采样率设置为 ${rate}Hz`, 'info');
    }

    // 启动音频缓冲
    async startAudioBuffering() {
        log("开始音频缓冲...", 'info');

        const timeout = 400;
        while (true) {
            const packets = await this.queue.dequeue(
                6,
                timeout,
                (count) => {
                    log(`缓冲超时，当前缓冲包数: ${count}，开始播放`, 'info');
                }
            );
            if (packets.length) {
                log(`已缓冲 ${packets.length} 个音频包，开始播放`, 'info');
                this.streamingContext.pushAudioBuffer(packets);
            }

            while (true) {
                const data = await this.queue.dequeue(99, 30);
                if (data.length) {
                    this.streamingContext.pushAudioBuffer(data);
                } else {
                    break;
                }
            }
        }
    }

    // 播放已缓冲的音频
    async playBufferedAudio() {
        try {
            this.audioContext = this.getAudioContext();

            if (!this.streamingContext) {
                this.streamingContext = createStreamingContext(
                    this.audioContext,
                    this.DOWNLINK_SAMPLE_RATE,
                    this.CHANNELS,
                    this.MIN_AUDIO_DURATION
                );
            }

            this.streamingContext.decodePcmFrames();
            this.streamingContext.startPlaying();

        } catch (error) {
            log(`播放已缓冲的音频出错: ${error.message}`, 'error');
            this.isPlaying = false;
            this.streamingContext = null;
        }
    }

    // 添加音频数据到队列
    enqueueAudioData(pcmData) {
        if (pcmData.length > 0) {
            this.queue.enqueue(pcmData);
        } else {
            log('收到空音频数据帧，可能是结束标志', 'warning');
            if (this.isPlaying && this.streamingContext) {
                this.streamingContext.endOfStream = true;
            }
        }
    }

    // 启动播放系统
    async start() {
        this.playBufferedAudio();
        this.startAudioBuffering();
    }

    // 获取音频包统计信息
    getAudioStats() {
        if (!this.streamingContext) {
            return {
                pendingDecode: 0,
                pendingPlay: 0,
                totalPending: 0
            };
        }

        const pendingDecode = this.streamingContext.getPendingDecodeCount();
        const pendingPlay = this.streamingContext.getPendingPlayCount();

        return {
            pendingDecode,  // 待处理包数
            pendingPlay,    // 待播放包数
            totalPending: pendingDecode + pendingPlay  // 总待处理包数
        };
    }

    // 清空所有音频缓冲并停止播放
    clearAllAudio() {
        log('AudioPlayer: 清空所有音频', 'info');

        // 清空接收队列（使用clear方法保持对象引用）
        this.queue.clear();

        // 清空流上下文的所有缓冲
        if (this.streamingContext) {
            this.streamingContext.clearAllBuffers();
        }

        log('AudioPlayer: 音频已清空', 'success');
    }
}

// 创建单例
let audioPlayerInstance = null;

export function getAudioPlayer() {
    if (!audioPlayerInstance) {
        audioPlayerInstance = new AudioPlayer();
    }
    return audioPlayerInstance;
}
