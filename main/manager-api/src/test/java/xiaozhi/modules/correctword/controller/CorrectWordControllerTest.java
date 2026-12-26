package xiaozhi.modules.correctword.controller;

import static org.mockito.ArgumentMatchers.argThat;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import org.junit.jupiter.api.Test;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;
import org.springframework.util.AntPathMatcher;

import xiaozhi.common.xss.XssFilter;
import xiaozhi.common.xss.XssProperties;
import xiaozhi.modules.correctword.service.CorrectWordFileService;

class CorrectWordControllerTest {

    @Test
    void listFiles_preserves_ampersand_in_file_name_through_request_filter() throws Exception {
        var service = mock(CorrectWordFileService.class);
        var mvc = MockMvcBuilders.standaloneSetup(new CorrectWordController(service))
                .addFilters(new XssFilter(new XssProperties(), new AntPathMatcher())).build();

        mvc.perform(get("/correct-word/file/list").queryParam("page", "1").queryParam("limit", "10")
                .queryParam("fileName", "A&B_50%")).andExpect(status().isOk());

        verify(service).listFiles(argThat(params -> "A&B_50%".equals(params.get("fileName"))));
    }

    @Test
    void listFiles_keeps_literal_entity_when_request_filter_is_disabled() throws Exception {
        var service = mock(CorrectWordFileService.class);
        var mvc = MockMvcBuilders.standaloneSetup(new CorrectWordController(service)).build();

        mvc.perform(get("/correct-word/file/list").queryParam("page", "1").queryParam("limit", "10")
                .queryParam("fileName", "A&amp;B")).andExpect(status().isOk());

        verify(service).listFiles(argThat(params -> "A&amp;B".equals(params.get("fileName"))));
    }
}
