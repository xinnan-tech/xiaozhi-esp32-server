package xiaozhi.modules.knowledge.controller;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyList;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.mockStatic;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;

import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;
import org.mockito.Mock;
import org.mockito.MockedStatic;
import org.mockito.junit.jupiter.MockitoExtension;

import xiaozhi.common.exception.ErrorCode;
import xiaozhi.common.exception.RenException;
import xiaozhi.common.utils.MessageUtils;
import xiaozhi.modules.knowledge.dao.DocumentDao;
import xiaozhi.modules.knowledge.dto.KnowledgeBaseDTO;
import xiaozhi.modules.knowledge.dto.document.RetrievalDTO;
import xiaozhi.modules.knowledge.entity.DocumentEntity;
import xiaozhi.modules.knowledge.rag.KnowledgeBaseAdapter;
import xiaozhi.modules.knowledge.rag.KnowledgeBaseAdapterFactory;
import xiaozhi.modules.knowledge.service.KnowledgeBaseService;
import xiaozhi.modules.knowledge.service.impl.KnowledgeFilesServiceImpl;
import xiaozhi.modules.security.user.SecurityUser;

@ExtendWith(MockitoExtension.class)
class KnowledgeRetrievalPermissionTest {
    private static final String BASE_URL = "http://ragflow.local";

    @Mock private KnowledgeBaseService datasets;
    @Mock private DocumentDao documentDao;
    @Mock private MockedStatic<SecurityUser> user;
    private KnowledgeFilesController controller;

    @BeforeEach
    void setUp() {
        user.when(SecurityUser::getUserId).thenReturn(1L);
        when(datasets.getByDatasetId("local-id")).thenReturn(dataset("current", 1L, "model"));
        controller = new KnowledgeFilesController(new KnowledgeFilesServiceImpl(datasets, documentDao, null, null),
                datasets);
    }

    @ParameterizedTest
    @ValueSource(booleans = { false, true })
    void retrievesFromOwnedDatasets(boolean multiDataset) {
        RetrievalDTO.TestReq req = new RetrievalDTO.TestReq();
        List<String> expected = multiDataset ? List.of("second", "current") : List.of("current");
        if (multiDataset) {
            req.setDatasetIds(expected);
        }
        stubDatasets(expected.stream().map(id -> dataset(id, 1L, "model")).toList());
        stubConfig("model", BASE_URL, "key");
        assertAdapterReceives(req, expected, null);
    }

    @Test
    void rejectsAnotherUsersDatasetEvenWhenPathIsOwned() {
        assertRejected(List.of("other"), List.of(dataset("other", 2L, "model")), ErrorCode.NO_PERMISSION);
    }

    @Test
    void rejectsMixedOwnership() {
        assertRejected(List.of("current", "other"),
                List.of(dataset("current", 1L, "model"), dataset("other", 2L, "model")), ErrorCode.NO_PERMISSION);
    }

    @Test
    void rejectsMissingDataset() {
        assertRejected(List.of("current", "missing"), List.of(dataset("current", 1L, "model")),
                ErrorCode.NO_PERMISSION);
    }

    @Test
    void rejectsOwnedDatasetsWithDifferentServers() {
        stubDatasets(List.of(dataset("current", 1L, "model"), dataset("second", 1L, "other-model")));
        stubConfig("model", BASE_URL, "key");
        stubConfig("other-model", "http://another-ragflow.local", "key");
        assertCode(ErrorCode.PARAMS_GET_ERROR, request(List.of("current", "second")));
    }

    @Test
    void allowsSameServerAcrossModelConfigs() {
        stubDatasets(List.of(dataset("current", 1L, "model"), dataset("second", 1L, "other-model")));
        stubConfig("model", BASE_URL, "key");
        stubConfig("other-model", BASE_URL, "key");
        assertAdapterReceives(request(List.of("current", "second")), List.of("current", "second"), null);
    }

    @Test
    void rejectsConfigWithoutBaseUrl() {
        stubDatasets(List.of(dataset("current", 1L, "model")));
        when(datasets.getRAGConfig("model")).thenReturn(Map.of("type", "ragflow", "api_key", "key"));
        assertCode(ErrorCode.RAG_API_ERROR_URL_NULL, request(List.of("current")));
    }

    @Test
    void rejectsTooManyDatasetIds() {
        List<String> requested = new ArrayList<>();
        for (int i = 0; i <= 100; i++) {
            requested.add("dataset-" + i);
        }
        assertCode(ErrorCode.PARAM_VALIDATE_FAILED, request(requested));
        verify(datasets, never()).getByDatasetIdList(anyList());
    }

    @Test
    void dedupesDatasetIdsBeforeQuery() {
        RetrievalDTO.TestReq req = request(List.of("current", "current"));
        when(datasets.getByDatasetIdList(List.of("current"))).thenReturn(List.of(dataset("current", 1L, "model")));
        stubConfig("model", BASE_URL, "key");
        assertAdapterReceives(req, List.of("current"), null);
    }

    @Test
    void normalizesLegacyIdToDatasetId() {
        RetrievalDTO.TestReq req = request(List.of("legacy-id"));
        stubDatasets(List.of(legacy("legacy-id", "rag-uuid", 1L, "model")));
        stubConfig("model", BASE_URL, "key");
        assertAdapterReceives(req, List.of("rag-uuid"), null);
    }

    @Test
    void rejectsForeignDocumentIds() {
        RetrievalDTO.TestReq req = request(List.of("current"));
        req.setDocumentIds(List.of("victim-doc"));
        stubDatasets(List.of(dataset("current", 1L, "model")));
        stubConfig("model", BASE_URL, "key");
        when(documentDao.selectList(any())).thenReturn(List.of(document("victim-doc", "other-dataset")));
        assertCode(ErrorCode.NO_PERMISSION, req);
    }

    @Test
    void rejectsDocumentIdsMissingLocally() {
        RetrievalDTO.TestReq req = request(List.of("current"));
        req.setDocumentIds(List.of("unknown-doc"));
        stubDatasets(List.of(dataset("current", 1L, "model")));
        stubConfig("model", BASE_URL, "key");
        when(documentDao.selectList(any())).thenReturn(List.of());
        // 影子表未同步不等于越权，不能报 NO_PERMISSION
        assertCode(ErrorCode.PARAM_VALIDATE_FAILED, req);
    }

    @Test
    void allowsOwnDocumentIds() {
        RetrievalDTO.TestReq req = request(List.of("current"));
        req.setDocumentIds(List.of("own-doc"));
        stubDatasets(List.of(dataset("current", 1L, "model")));
        stubConfig("model", BASE_URL, "key");
        when(documentDao.selectList(any())).thenReturn(List.of(document("own-doc", "current")));
        assertAdapterReceives(req, List.of("current"), List.of("own-doc"));
    }

    private void assertRejected(List<String> requested, List<KnowledgeBaseDTO> found, int expectedCode) {
        stubDatasets(found);
        assertCode(expectedCode, request(requested));
        verify(datasets, never()).getRAGConfig(any());
    }

    /**
     * 断言发给适配器的 ID 与预期一致。
     */
    private void assertAdapterReceives(RetrievalDTO.TestReq req, List<String> expectedDatasetIds,
            List<String> expectedDocumentIds) {
        KnowledgeBaseAdapter adapter = mock(KnowledgeBaseAdapter.class);
        Map<String, Object> config = Map.of("type", "ragflow", "base_url", BASE_URL, "api_key", "key");
        try (MockedStatic<KnowledgeBaseAdapterFactory> factory = mockStatic(KnowledgeBaseAdapterFactory.class)) {
            factory.when(() -> KnowledgeBaseAdapterFactory.isAdapterTypeRegistered("ragflow")).thenReturn(true);
            factory.when(() -> KnowledgeBaseAdapterFactory.getAdapter("ragflow", config)).thenReturn(adapter);
            controller.retrievalTest("local-id", req);
            assertEquals(expectedDatasetIds, req.getDatasetIds());
            if (expectedDocumentIds != null) {
                assertEquals(expectedDocumentIds, req.getDocumentIds());
            }
            verify(adapter).retrievalTest(req);
        }
    }

    private void assertCode(int expectedCode, RetrievalDTO.TestReq req) {
        try (MockedStatic<MessageUtils> messages = mockStatic(MessageUtils.class)) {
            RenException error = assertThrows(RenException.class, () -> controller.retrievalTest("local-id", req));
            assertEquals(expectedCode, error.getCode());
        }
    }

    private void stubDatasets(List<KnowledgeBaseDTO> found) {
        when(datasets.getByDatasetIdList(anyList())).thenReturn(found);
    }

    private void stubConfig(String modelId, String baseUrl, String apiKey) {
        when(datasets.getRAGConfig(modelId))
                .thenReturn(Map.of("type", "ragflow", "base_url", baseUrl, "api_key", apiKey));
    }

    private static RetrievalDTO.TestReq request(List<String> datasetIds) {
        RetrievalDTO.TestReq req = new RetrievalDTO.TestReq();
        req.setDatasetIds(datasetIds);
        req.setQuestion("question");
        return req;
    }

    private static KnowledgeBaseDTO dataset(String id, long creator, String modelId) {
        return legacy(id, id, creator, modelId);
    }

    private static KnowledgeBaseDTO legacy(String id, String datasetId, long creator, String modelId) {
        KnowledgeBaseDTO dataset = new KnowledgeBaseDTO();
        dataset.setId(id);
        dataset.setDatasetId(datasetId);
        dataset.setCreator(creator);
        dataset.setRagModelId(modelId);
        return dataset;
    }

    private static DocumentEntity document(String documentId, String datasetId) {
        DocumentEntity document = new DocumentEntity();
        document.setDocumentId(documentId);
        document.setDatasetId(datasetId);
        return document;
    }
}
