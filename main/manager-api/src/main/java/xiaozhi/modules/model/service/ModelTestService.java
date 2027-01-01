package xiaozhi.modules.model.service;

import xiaozhi.modules.model.dto.ModelTestResultDTO;

/**
 * 模型连通性测试服务
 */
public interface ModelTestService {

    /**
     * 测试指定模型配置的连通性
     *
     * @param id 模型配置ID
     * @return 测试结果
     */
    ModelTestResultDTO testModel(String id);
}
