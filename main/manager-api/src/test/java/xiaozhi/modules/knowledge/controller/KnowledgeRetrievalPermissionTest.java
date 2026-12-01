package xiaozhi.modules.knowledge.controller;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.mockStatic;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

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
import xiaozhi.modules.knowledge.dto.KnowledgeBaseDTO;
import xiaozhi.modules.knowledge.dto.document.RetrievalDTO;
import xiaozhi.modules.knowledge.rag.KnowledgeBaseAdapter;
import xiaozhi.modules.knowledge.rag.KnowledgeBaseAdapterFactory;
import xiaozhi.modules.knowledge.service.KnowledgeBaseService;
import xiaozhi.modules.knowledge.service.impl.KnowledgeFilesServiceImpl;
import xiaozhi.modules.security.user.SecurityUser;

@ExtendWith(MockitoExtension.class)
class KnowledgeRetrievalPermissionTest {
    @Mock private KnowledgeBaseService datasets;
    @Mock private MockedStatic<SecurityUser> user;
    private KnowledgeFilesController controller;

    @BeforeEach
    void setUp() {
        user.when(SecurityUser::getUserId).thenReturn(1L);
        when(datasets.getByDatasetId("local-id")).thenReturn(dataset("current", 1L, "model"));
        controller = new KnowledgeFilesController(new KnowledgeFilesServiceImpl(datasets, null, null, null), datasets);
    }

    @ParameterizedTest
    @ValueSource(booleans = {false, true})
    void retrievesFromOwnedDatasets(boolean multiDataset) {
        RetrievalDTO.TestReq req = new RetrievalDTO.TestReq();
        List<String> expected = multiDataset ? List.of("second", "current") : List.of("current");
        if (multiDataset) {
            req.setDatasetIds(expected);
        }
        when(datasets.getByDatasetIdList(expected)).thenReturn(expected.stream()
                .map(id -> dataset(id, 1L, "model")).toList());
        Map<String, Object> config = Map.of("type", "ragflow");
        when(datasets.getRAGConfig("model")).thenReturn(config);
        KnowledgeBaseAdapter adapter = mock(KnowledgeBaseAdapter.class);
        try (MockedStatic<KnowledgeBaseAdapterFactory> factory = mockStatic(KnowledgeBaseAdapterFactory.class)) {
            factory.when(() -> KnowledgeBaseAdapterFactory.isAdapterTypeRegistered("ragflow")).thenReturn(true);
            factory.when(() -> KnowledgeBaseAdapterFactory.getAdapter("ragflow", config)).thenReturn(adapter);
            controller.retrievalTest("local-id", req);
            assertEquals(expected, req.getDatasetIds());
            verify(adapter).retrievalTest(req);
        }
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
        assertRejected(List.of("current", "missing"), List.of(dataset("current", 1L, "model")), ErrorCode.NO_PERMISSION);
    }

    @Test
    void rejectsOwnedDatasetsWithDifferentProviderConfigs() {
        assertRejected(List.of("current", "second"),
                List.of(dataset("current", 1L, "model"), dataset("second", 1L, "other-model")),
                ErrorCode.PARAMS_GET_ERROR);
    }

    private void assertRejected(List<String> requested, List<KnowledgeBaseDTO> found, int expectedCode) {
        RetrievalDTO.TestReq req = new RetrievalDTO.TestReq();
        req.setDatasetIds(requested);
        when(datasets.getByDatasetIdList(requested)).thenReturn(found);
        try (MockedStatic<MessageUtils> messages = mockStatic(MessageUtils.class)) {
            RenException error = assertThrows(RenException.class, () -> controller.retrievalTest("local-id", req));
            assertEquals(expectedCode, error.getCode());
            verify(datasets, never()).getRAGConfig(any());
        }
    }

    private static KnowledgeBaseDTO dataset(String id, long creator, String modelId) {
        KnowledgeBaseDTO dataset = new KnowledgeBaseDTO();
        dataset.setDatasetId(id);
        dataset.setCreator(creator);
        dataset.setRagModelId(modelId);
        return dataset;
    }
}
