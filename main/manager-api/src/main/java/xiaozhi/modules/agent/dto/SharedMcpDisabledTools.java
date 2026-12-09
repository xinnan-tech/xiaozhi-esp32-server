package xiaozhi.modules.agent.dto;

import java.util.List;
import java.util.Map;
import java.util.TreeMap;
import java.util.TreeSet;

/** Reject non-string names before Jackson can coerce them, for both PUT and snapshot restore. */
final class SharedMcpDisabledTools {
    private SharedMcpDisabledTools() {}

    static Map<String, List<String>> normalize(Map<String, ?> value) {
        if (value == null) return null;
        Map<String, List<String>> normalized = new TreeMap<>();
        value.forEach((server, names) -> {
            if (server == null || server.isBlank() || !(names instanceof List<?> list)) {
                throw new IllegalArgumentException("Invalid shared MCP service or tool list");
            }
            TreeSet<String> unique = new TreeSet<>();
            for (Object name : list) {
                if (!(name instanceof String tool) || tool.isBlank()) {
                    throw new IllegalArgumentException("Invalid shared MCP tool name");
                }
                unique.add(tool);
            }
            if (!unique.isEmpty()) normalized.put(server, List.copyOf(unique));
        });
        return normalized;
    }
}
