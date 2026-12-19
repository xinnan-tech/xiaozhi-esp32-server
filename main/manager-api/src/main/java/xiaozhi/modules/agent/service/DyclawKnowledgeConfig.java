package xiaozhi.modules.agent.service;

import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.SecureRandom;
import java.util.Arrays;
import java.util.Base64;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.UUID;

import javax.crypto.Cipher;
import javax.crypto.spec.GCMParameterSpec;
import javax.crypto.spec.SecretKeySpec;

import xiaozhi.common.exception.RenException;
import xiaozhi.common.utils.JsonUtils;
import xiaozhi.modules.agent.entity.AgentPluginMapping;

public final class DyclawKnowledgeConfig {
    public static final String PLUGIN_ID = "SYSTEM_PLUGIN_DYCLAW_KNOWLEDGE";
    private static final List<String> PUBLIC_FIELDS = List.of("url", "username", "knowledge_session_id");
    private static final SecureRandom RANDOM = new SecureRandom();
    private static final int NONCE_SIZE = 12;

    private final String encodedKey;
    private final String allowedOrigins;

    public DyclawKnowledgeConfig(String encodedKey, String allowedOrigins) {
        this.encodedKey = encodedKey;
        this.allowedOrigins = allowedOrigins;
    }

    public static DyclawKnowledgeConfig fromEnvironment() {
        return new DyclawKnowledgeConfig(System.getenv("XIAOZHI_DYCLAW_CREDENTIAL_KEY"),
                System.getenv("XIAOZHI_DYCLAW_ALLOWED_ORIGINS"));
    }

    public static Map<String, Object> publicParams(Map<String, Object> params) {
        Map<String, Object> result = new HashMap<>();
        if (params != null) {
            for (String field : PUBLIC_FIELDS) {
                if (params.get(field) instanceof String value) {
                    result.put(field, value);
                }
            }
        }
        return result;
    }

    private static Map<String, Object> publicParams(AgentPluginMapping mapping) {
        return publicParams(mapping == null ? null : JsonUtils.parseMap(mapping.getParamInfo()));
    }

    public void prepareSave(AgentPluginMapping mapping, AgentPluginMapping previous, Map<String, Object> params,
            String password) {
        Map<String, Object> publicParams = publicParams(params);
        validate(publicParams);
        mapping.setParamInfo(JsonUtils.toJsonString(publicParams));
        if (password == null || password.isBlank()) {
            String existing = reusablePassword(mapping.getAgentId(), publicParams, previous);
            if (existing == null) {
                throw new RenException("请填写 DYCLAW 密码；首次配置或更换 URL、用户名时需要重新输入");
            }
            if (!runtimeParams(previous).containsKey("password")) {
                throw new RenException("无法读取原 DYCLAW 密码，请检查部署密钥或重新填写密码");
            }
            mapping.setDyclawPasswordCiphertext(existing);
        } else {
            if (password.length() > 1024) {
                throw new RenException("DYCLAW 密码不能超过 1024 个字符");
            }
            try {
                byte[] nonce = new byte[NONCE_SIZE];
                RANDOM.nextBytes(nonce);
                byte[] encrypted = cipher(Cipher.ENCRYPT_MODE, nonce, mapping.getAgentId(), publicParams)
                        .doFinal(password.getBytes(StandardCharsets.UTF_8));
                byte[] payload = Arrays.copyOf(nonce, nonce.length + encrypted.length);
                System.arraycopy(encrypted, 0, payload, nonce.length, encrypted.length);
                mapping.setDyclawPasswordCiphertext(Base64.getEncoder().encodeToString(payload));
            } catch (GeneralSecurityException | IllegalArgumentException exception) {
                throw new RenException("DYCLAW 密码无法加密，请管理员检查部署密钥");
            }
        }
    }

    public static String reusablePassword(String agentId, Map<String, Object> params, AgentPluginMapping previous) {
        if (previous == null || !Objects.equals(agentId, previous.getAgentId())) {
            return null;
        }
        Map<String, Object> oldParams = publicParams(previous);
        return Objects.equals(params.get("url"), oldParams.get("url"))
                && Objects.equals(params.get("username"), oldParams.get("username"))
                        ? previous.getDyclawPasswordCiphertext() : null;
    }

    public Map<String, Object> runtimeParams(AgentPluginMapping mapping) {
        Map<String, Object> params = publicParams(mapping);
        String encrypted = mapping.getDyclawPasswordCiphertext();
        if (encrypted != null && params.containsKey("url") && params.containsKey("username")) {
            try {
                byte[] payload = Base64.getDecoder().decode(encrypted);
                if (payload.length > NONCE_SIZE) {
                    byte[] plain = cipher(Cipher.DECRYPT_MODE, Arrays.copyOf(payload, NONCE_SIZE),
                            mapping.getAgentId(), params).doFinal(payload, NONCE_SIZE, payload.length - NONCE_SIZE);
                    params.put("password", new String(plain, StandardCharsets.UTF_8));
                }
            } catch (GeneralSecurityException | IllegalArgumentException exception) {
                return params;
            }
        }
        return params;
    }

    private static String origin(String value) {
        URI uri = URI.create(value.strip());
        if (!"https".equals(uri.getScheme()) || uri.getHost() == null || uri.getRawUserInfo() != null
                || uri.getRawQuery() != null || uri.getRawFragment() != null
                || !(uri.getRawPath().isEmpty() || "/".equals(uri.getRawPath()))
                || uri.getRawAuthority().endsWith(":") || uri.getPort() == 0 || uri.getPort() > 65535) {
            throw new IllegalArgumentException("Invalid HTTPS origin");
        }
        return "https://" + uri.getRawAuthority();
    }

    private void validate(Map<String, Object> params) {
        for (String field : PUBLIC_FIELDS) {
            if (!(params.get(field) instanceof String text) || text.isBlank()) {
                throw new RenException("请填写 DYCLAW 的 URL、用户名和知识库 Session ID");
            }
            params.put(field, text.strip());
        }
        try {
            String url = origin((String) params.get("url"));
            String approved = allowedOrigins == null ? "" : allowedOrigins;
            if (Arrays.stream(approved.split(",")).filter(entry -> !entry.isBlank())
                    .map(DyclawKnowledgeConfig::origin).noneMatch(url::equals)) {
                throw new RenException("DYCLAW URL 未获批准，请联系管理员配置允许的地址");
            }
            params.put("url", url);
        } catch (IllegalArgumentException exception) {
            throw new RenException("DYCLAW URL 必须是获批准的 HTTPS 根地址");
        }
        try {
            String value = (String) params.get("knowledge_session_id");
            if (!UUID.fromString(value).toString().equalsIgnoreCase(value)) {
                throw new IllegalArgumentException("Invalid UUID");
            }
        } catch (IllegalArgumentException exception) {
            throw new RenException("DYCLAW 知识库 Session ID 必须是有效的 UUID");
        }
    }

    private Cipher cipher(int mode, byte[] nonce, String agentId, Map<String, Object> params)
            throws GeneralSecurityException {
        byte[] key = Base64.getDecoder().decode(encodedKey == null ? "" : encodedKey.strip());
        if (key.length != 32) {
            throw new IllegalArgumentException("Invalid DYCLAW credential key");
        }
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(mode, new SecretKeySpec(key, "AES"), new GCMParameterSpec(128, nonce));
        cipher.updateAAD(JsonUtils.toJsonString(List.of(PLUGIN_ID, agentId, params.get("url"), params.get("username")))
                .getBytes(StandardCharsets.UTF_8));
        return cipher;
    }
}
