//功能配置工具
import Api from "@/apis/api";
import store from "@/store";

// 单次拉取功能配置的最长等待时间，避免请求链路异常时 Promise 永久挂起。
// 底层单次请求超时 30 秒（fly.config.timeout），凭证临近过期时还会先串一次
// 30 秒的静默刷新再发请求，最坏约 60 秒，超时必须覆盖该上限，否则慢请求会被误判失败
const INIT_TIMEOUT_MS = 65000;

class FeatureManager {
    constructor() {
        this.defaultFeatures = {
            voiceprintRecognition: {
                name: 'feature.voiceprintRecognition.name',
                enabled: false,
                description: 'feature.voiceprintRecognition.description'
            },
            voiceClone: {
                name: 'feature.voiceClone.name',
                enabled: false,
                description: 'feature.voiceClone.description'
            },
            knowledgeBase: {
                name: 'feature.knowledgeBase.name',
                enabled: false,
                description: 'feature.knowledgeBase.description'
            },
            mcpAccessPoint: {
                name: 'feature.mcpAccessPoint.name',
                enabled: false,
                description: 'feature.mcpAccessPoint.description'
            },
            vad: {
                name: 'feature.vad.name',
                enabled: false,
                description: 'feature.vad.description'
            },
            asr: {
                name: 'feature.asr.name',
                enabled: false,
                description: 'feature.asr.description'
            },
            addressBook: {
                name: 'feature.addressBook.name',
                enabled: false,
                description: 'feature.addressBook.description'
            }
        };
        this.currentFeatures = { ...this.defaultFeatures }; // 当前内存中的配置
        this.initialized = false;
        this.fetchSucceeded = false;
        this.initPromise = null;
        // 初始化代次号：每次发起 init 自增，用于丢弃被取代的旧响应
        this.initGeneration = 0;
    }

    /**
     * 等待初始化完成
     * 失败时也会结算，并释放缓存的 Promise，便于下次调用重新发起请求重试
     */
    async waitForInitialization() {
        if (!this.initPromise) {
            const promise = this.init();
            this.initPromise = promise;
            promise.then(() => {
                if (this.initPromise === promise && !this.fetchSucceeded) {
                    this.initPromise = null;
                }
            });
        }
        await this.initPromise;
        // 返回本次拉取是否成功，调用方据此区分成功与失败（initialized 仅表示流程已结束）
        return this.fetchSucceeded;
    }

    /**
     * 初始化功能配置
     */
    async init() {
        const generation = ++this.initGeneration;
        const isStale = () => generation !== this.initGeneration;
        try {
            // 从pub-config接口获取配置
            const config = await this.getConfigFromPubConfig(isStale);
            // 已有更新的初始化（如 saveConfig 后的重新拉取），丢弃旧结果
            if (isStale()) return;
            if (config) {
                this.currentFeatures = { ...config }; // 保存到内存
                this.initialized = true;
                this.fetchSucceeded = true;
                return;
            }
        } catch (error) {
            if (isStale()) return;
            console.warn('从pub-config接口获取配置失败:', error);
        }

        if (isStale()) return;
        // 获取失败：保留当前已有配置，不覆盖为默认全关；后续调用可重试
        this.fetchSucceeded = false;
        this.initialized = true;
    }

    /**
     * 更新config缓存
     */
    updateConfigCache(config) {
        store.commit('setPubConfig', config);
        localStorage.setItem('pubConfig', JSON.stringify(config));
    }

    /**
     * 从pub-config接口获取配置
     * 任何分支都必须 settle：成功 resolve features，失败 resolve null
     */
    async getConfigFromPubConfig(isStale) {
        return new Promise((resolve) => {
            let settled = false;
            let timer = null;
            const finish = (features) => {
                if (settled) return;
                settled = true;
                if (timer) clearTimeout(timer);
                resolve(features || null);
            };

            timer = setTimeout(() => {
                console.warn('获取功能配置超时，稍后重试');
                finish(null);
            }, INIT_TIMEOUT_MS);

            const handleResult = (result) => {
                // 已结算（如超时后）不再处理晚到的响应，避免写缓存与内存配置不一致
                if (settled) return;
                // 已被更新代次取代的旧响应直接丢弃，避免覆盖新配置
                if (typeof isStale === 'function' && isStale()) {
                    finish(null);
                    return;
                }
                // 检查返回结果的结构
                if (result && result.status === 200) {
                    // 检查是否有data字段
                    if (result.data) {
                        const configCache = result.data.data || {};
                        // 检查是否有code字段，如果有则按照code判断
                        if (result.data.code !== undefined) {
                            if (result.data.code === 0 && result.data.data && result.data.data.systemWebMenu) {
                                try {
                                    let config;
                                    if (typeof result.data.data.systemWebMenu === 'string') {
                                        // 如果是字符串，需要解析JSON
                                        config = JSON.parse(result.data.data.systemWebMenu);
                                    } else {
                                        // 如果已经是对象，直接使用
                                        config = result.data.data.systemWebMenu;
                                    }

                                    // 检查配置中是否包含features对象
                                    if (config && config.features) {
                                        // 确保knowledgeBase功能存在且配置正确
                                        if (!config.features.knowledgeBase) {
                                            console.warn('配置中缺少knowledgeBase功能，合并默认配置');
                                            config.features = { ...this.defaultFeatures, ...config.features };
                                        }
                                        configCache.systemWebMenu = config;
                                        this.updateConfigCache(configCache);
                                        finish(config.features);
                                    } else {
                                        console.warn('配置中缺少features对象，保留当前配置');
                                        finish(null);
                                    }
                                } catch (error) {
                                    console.warn('处理systemWebMenu配置失败:', error);
                                    finish(null);
                                }
                            } else {
                                console.warn('接口返回code不为0或缺少必要数据，保留当前配置');
                                finish(null);
                            }
                        } else {
                            // 如果没有code字段，直接检查systemWebMenu
                            if (result.data && result.data.systemWebMenu) {
                                try {
                                    let config;
                                    if (typeof result.data.systemWebMenu === 'string') {
                                        // 如果是字符串，需要解析JSON
                                        config = JSON.parse(result.data.systemWebMenu);
                                    } else {
                                        // 如果已经是对象，直接使用
                                        config = result.data.systemWebMenu;
                                    }

                                    // 检查配置中是否包含features对象
                                    if (config && config.features) {
                                        // 确保knowledgeBase功能存在且配置正确
                                        if (!config.features.knowledgeBase) {
                                            console.warn('配置中缺少knowledgeBase功能，合并默认配置');
                                            config.features = { ...this.defaultFeatures, ...config.features };
                                        }
                                        configCache.systemWebMenu = config;
                                        this.updateConfigCache(configCache);
                                        finish(config.features);
                                    } else {
                                        console.warn('配置中缺少features对象，保留当前配置');
                                        finish(null);
                                    }
                                } catch (error) {
                                    console.warn('处理systemWebMenu配置失败:', error);
                                    finish(null);
                                }
                            } else {
                                console.warn('接口返回缺少systemWebMenu数据，保留当前配置');
                                finish(null);
                            }
                        }
                    } else {
                        console.warn('接口返回数据中缺少data字段，保留当前配置');
                        finish(null);
                    }
                } else {
                    console.warn('pub-config接口调用失败，保留当前配置');
                    finish(null);
                }
            };

            try {
                Api.user.getPubConfig(handleResult, () => {
                    // 失败回调（业务 code 非 0 或静默刷新失败）必须 settle，否则初始化会永久挂起
                    // HTTP 非 200 走 networkFail 重试链路，不会进入这里
                    console.warn('pub-config接口返回失败，保留当前配置');
                    finish(null);
                });
            } catch (error) {
                console.warn('从pub-config接口获取配置失败:', error);
                finish(null);
            }
        });
    }

    /**
     * 获取当前配置
     */
    getCurrentConfig() {
        // 返回内存中的当前配置
        return this.currentFeatures;
    }

    /**
     * 保存配置到后端API
     */
    async saveConfig(config) {
        try {
            // 更新内存中的配置
            this.currentFeatures = { ...config };

            // 异步保存到后端API
            this.saveConfigToAPI(config).catch(error => {
                console.warn('保存配置到API失败:', error);
            }).finally(() => {
                // 作废在途初始化并重新拉取，避免旧请求晚到覆盖刚保存的配置
                this.initPromise = null;
                this.waitForInitialization();
            });

            // 触发配置变更事件
            window.dispatchEvent(new CustomEvent('featureConfigChanged', {
                detail: config
            }));
        } catch (error) {
            console.error('保存功能配置失败:', error);
        }
    }

    /**
     * 保存配置到后端API
     */
    async saveConfigToAPI(config) {
        return new Promise((resolve) => {
            // 直接使用已知的ID（600）更新参数
            Api.admin.updateParam(
                {
                    id: 600,
                    paramCode: 'system-web.menu',
                    paramValue: JSON.stringify({
                        features: config,
                        groups: {
                            featureManagement: ["voiceprintRecognition", "voiceClone", "knowledgeBase", "mcpAccessPoint", "addressBook"],
                            voiceManagement: ["vad", "asr"]
                        }
                    }),
                    valueType: 'json',
                    remark: '系统功能菜单配置'
                },
                (updateResult) => {
                    if (updateResult.code === 0) {
                        resolve();
                    } else {
                        // 如果更新失败，可能是参数不存在或其他错误，记录但不阻止保存到localStorage
                        console.warn('更新参数失败:', updateResult.msg);
                        resolve(); // 不阻止保存到localStorage
                    }
                },
                (error) => {
                    console.warn('更新参数失败:', error);
                    resolve(); // 不阻止保存到localStorage
                }
            );
        });
    }



    /**
     * 获取所有功能配置
     */
    getAllFeatures() {
        return this.getCurrentConfig();
    }

    /**
     * 获取简化的配置对象（用于首页组件）
     */
    getConfig() {
        const features = this.getAllFeatures();
        return {
            voiceprintRecognition: features.voiceprintRecognition?.enabled || false,
            voiceClone: features.voiceClone?.enabled || false,
            knowledgeBase: features.knowledgeBase?.enabled || false,
            mcpAccessPoint: features.mcpAccessPoint?.enabled || false,
            vad: features.vad?.enabled || false,
            asr: features.asr?.enabled || false,
            addressBook: features.addressBook?.enabled || false
        };
    }

    /**
     * 获取指定功能的状态
     */
    getFeatureStatus(featureKey) {
        const features = this.getAllFeatures();
        return features[featureKey]?.enabled || false;
    }

    /**
     * 设置功能状态
     */
    setFeatureStatus(featureKey, enabled) {
        const features = this.getAllFeatures();
        if (features[featureKey]) {
            features[featureKey].enabled = enabled;
            this.saveConfig(features);
            return true;
        }
        return false;
    }

    /**
     * 启用功能
     */
    enableFeature(featureKey) {
        return this.setFeatureStatus(featureKey, true);
    }

    /**
     * 禁用功能
     */
    disableFeature(featureKey) {
        return this.setFeatureStatus(featureKey, false);
    }

    /**
     * 切换功能状态
     */
    toggleFeature(featureKey) {
        const currentStatus = this.getFeatureStatus(featureKey);
        return this.setFeatureStatus(featureKey, !currentStatus);
    }

    /**
     * 重置所有功能为默认状态
     */
    resetToDefault() {
        this.saveConfig(this.defaultFeatures);
    }

    /**
     * 批量更新功能状态
     */
    updateFeatures(featureUpdates) {
        const features = this.getAllFeatures();
        Object.keys(featureUpdates).forEach(featureKey => {
            if (features[featureKey]) {
                features[featureKey].enabled = featureUpdates[featureKey];
            } else if (this.defaultFeatures[featureKey]) {
                features[featureKey] = { ...this.defaultFeatures[featureKey] };
                features[featureKey].enabled = featureUpdates[featureKey];
            }
        });
        this.saveConfig(features);
    }

    /**
     * 获取已启用的功能列表
     */
    getEnabledFeatures() {
        const features = this.getAllFeatures();
        return Object.keys(features).filter(key => features[key].enabled);
    }

    /**
     * 检查功能是否启用
     */
    isFeatureEnabled(featureKey) {
        return this.getFeatureStatus(featureKey);
    }
}

// 创建单例实例
const featureManager = new FeatureManager();

export default featureManager;