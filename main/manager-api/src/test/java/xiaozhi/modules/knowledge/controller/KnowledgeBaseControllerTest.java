package xiaozhi.modules.knowledge.controller;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

import java.util.List;
import java.util.Map;

import org.junit.jupiter.api.Test;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;

import cn.hutool.json.JSONObject;
import xiaozhi.modules.knowledge.service.impl.KnowledgeBaseServiceImpl;
import xiaozhi.modules.model.dao.ModelConfigDao;
import xiaozhi.modules.model.entity.ModelConfigEntity;

class KnowledgeBaseControllerTest {
    @Test
    void ragModelListReturnsOnlyIdAndModelName() {
        ModelConfigEntity model = new ModelConfigEntity();
        model.setId("rag-1");
        model.setModelName("RAGFlow");
        model.setConfigJson(new JSONObject().set("api_key", "test-key"));

        ModelConfigDao modelDao = mock(ModelConfigDao.class);
        when(modelDao.selectList(any())).thenReturn(List.of(model));
        KnowledgeBaseServiceImpl service = new KnowledgeBaseServiceImpl(null, null, null, modelDao, null);
        KnowledgeBaseController controller = new KnowledgeBaseController(service, null);

        ObjectMapper mapper = new ObjectMapper();
        JsonNode response = mapper.valueToTree(controller.getRAGModels());
        JsonNode expectedModels = mapper.valueToTree(List.of(Map.of("id", "rag-1", "modelName", "RAGFlow")));
        assertEquals(expectedModels, response.get("data"));
    }
}
