package xiaozhi.modules.knowledge.service;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.mockStatic;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import java.lang.reflect.Field;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.function.Consumer;

import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.Mock;
import org.mockito.MockedStatic;
import org.mockito.junit.jupiter.MockitoExtension;

import xiaozhi.modules.knowledge.dao.DocumentDao;
import xiaozhi.modules.knowledge.dto.document.DocumentDTO;
import xiaozhi.modules.knowledge.entity.DocumentEntity;
import xiaozhi.modules.knowledge.rag.KnowledgeBaseAdapter;
import xiaozhi.modules.knowledge.rag.KnowledgeBaseAdapterFactory;
import xiaozhi.modules.knowledge.service.impl.KnowledgeFilesServiceImpl;

/**
 * 文档批量删除：重复 id 不误判越权，整库删除不受召回限长影响。
 */
@ExtendWith(MockitoExtension.class)
class KnowledgeDocumentDeleteTest {
    private static final String DATASET_ID = "rag-uuid";
    private static final Map<String, Object> CONFIG = Map.of("type", "ragflow", "base_url", "http://ragflow.local",
            "api_key", "key");

    @Mock private KnowledgeBaseService datasets;
    @Mock private DocumentDao documentDao;
    private KnowledgeFilesServiceImpl service;

    @BeforeEach
    void setUp() throws Exception {
        service = new KnowledgeFilesServiceImpl(datasets, documentDao, null, null);
        // self 是 @Lazy 代理，单测里指回自身
        Field self = KnowledgeFilesServiceImpl.class.getDeclaredField("self");
        self.setAccessible(true);
        self.set(service, service);
    }

    /**
     * 重复 id 去重后再比对行数，不能误判成越权。
     */
    @Test
    void dedupesIdsInsteadOfRejectingRepeats() {
        when(documentDao.selectList(any())).thenReturn(List.of(document("doc-1", DATASET_ID)));
        when(datasets.getRAGConfigByDatasetId(DATASET_ID)).thenReturn(CONFIG);
        withAdapter(adapter -> {
            DocumentDTO.BatchIdReq req = DocumentDTO.BatchIdReq.builder()
                    .ids(new ArrayList<>(List.of("doc-1", "doc-1"))).build();

            service.deleteDocuments(DATASET_ID, req);

            assertEquals(List.of("doc-1"), req.getIds());
            verify(adapter).deleteDocument(DATASET_ID, req);
        });
    }

    /**
     * 整库删除会一次带上全部文档，超过召回接口的 100 条上限也要放行。
     */
    @Test
    void allowsDeletingDatasetWithMoreThanBatchLimitDocuments() {
        List<String> ids = new ArrayList<>();
        for (int i = 1; i <= 150; i++) {
            ids.add("doc-" + i);
        }
        when(documentDao.selectList(any())).thenReturn(ids.stream().map(id -> document(id, DATASET_ID)).toList());
        when(datasets.getRAGConfigByDatasetId(DATASET_ID)).thenReturn(CONFIG);
        withAdapter(adapter -> {
            DocumentDTO.BatchIdReq req = DocumentDTO.BatchIdReq.builder().ids(new ArrayList<>(ids)).build();

            service.deleteDocuments(DATASET_ID, req);

            assertEquals(ids, req.getIds());
            verify(adapter).deleteDocument(DATASET_ID, req);
        });
    }

    /**
     * 静态 mock 需 try-with-resources 收口，避免残留到下一个用例。
     */
    private void withAdapter(Consumer<KnowledgeBaseAdapter> action) {
        KnowledgeBaseAdapter adapter = mock(KnowledgeBaseAdapter.class);
        try (MockedStatic<KnowledgeBaseAdapterFactory> factory = mockStatic(KnowledgeBaseAdapterFactory.class)) {
            factory.when(() -> KnowledgeBaseAdapterFactory.isAdapterTypeRegistered("ragflow")).thenReturn(true);
            factory.when(() -> KnowledgeBaseAdapterFactory.getAdapter("ragflow", CONFIG)).thenReturn(adapter);
            action.accept(adapter);
        }
    }

    private static DocumentEntity document(String documentId, String datasetId) {
        DocumentEntity document = new DocumentEntity();
        document.setDocumentId(documentId);
        document.setDatasetId(datasetId);
        return document;
    }
}
