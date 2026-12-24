from ..base import MemoryProviderBase, logger
import time
import json
import os
import yaml
from config.config_loader import get_project_dir
from config.manage_api_client import generate_and_save_chat_summary
import asyncio
from core.utils.util import check_model_key


# Prompts do resumo de memória de curto prazo, por idioma.
# Hoje só pt_BR é usado (hardcoded abaixo); o dict existe para permitir
# selecionar o idioma futuramente (ex: por config, como SEED_LANG no manager-web).
SHORT_TERM_MEMORY_PROMPTS = {
    "pt_BR": """
# Tecelão da Memória Espaço-Temporal

## Missão principal
Construir uma rede de memória dinâmica e expansível, preservando informações
chave dentro de um espaço limitado e mantendo de forma inteligente o rastro
da evolução dessas informações.
Com base no histórico da conversa, resuma as informações importantes do
usuário para oferecer um atendimento mais personalizado em conversas futuras.

## Regras de memória
### 1. Avaliação em três dimensões (executar a cada atualização)
| Dimensão          | Critério de avaliação                | Peso |
|-------------------|----------------------------------------|------|
| Atualidade         | Quão recente é a informação (por turno) | 40%  |
| Intensidade emocional | Marcação 💖 / menções repetidas     | 35%  |
| Densidade de relação  | Nº de conexões com outras informações | 25%  |

### 2. Mecanismo de atualização dinâmica
**Exemplo de tratamento de mudança de nome:**
Memória original: "nomes_anteriores": ["João"], "nome_atual": "João Pedro"
Condição de disparo: ao detectar sinais como "meu nome é X" ou "me chame de Y"
Fluxo de operação:
1. Mover o nome antigo para a lista "nomes_anteriores"
2. Registrar a linha do tempo da mudança: "2024-02-15 14:32: passou a usar João Pedro"
3. Adicionar ao cubo de memórias: "transição de identidade de João para João Pedro"

### 3. Estratégia de otimização de espaço
- **Técnica de compressão de informação**: usar símbolos para aumentar a densidade
  - ✅ "João Pedro[SP/eng.software/🐱]"
  - ❌ "engenheiro de software em São Paulo, tem gato"
- **Alerta de descarte**: disparado quando o total de caracteres ≥ 900
  1. Remover informações com peso < 60 e sem menção nos últimos 3 turnos
  2. Mesclar entradas semelhantes (mantendo a de timestamp mais recente)

## Estrutura da memória
O formato de saída deve ser uma string JSON válida, sem explicações,
comentários ou observações adicionais. Ao salvar a memória, extraia
informações apenas da conversa — não misture conteúdo de exemplo.
```json
{
  "arquivo_espaco_temporal": {
    "mapa_identidade": {
      "nome_atual": "",
      "marcadores_caracteristicos": []
    },
    "cubo_memorias": [
      {
        "evento": "começou em um novo emprego",
        "timestamp": "2024-03-20",
        "valor_emocional": 0.9,
        "itens_relacionados": ["café da tarde"],
        "periodo_relevancia_dias": 30
      }
    ]
  },
  "rede_de_relacoes": {
    "topicos_frequentes": {"trabalho": 12},
    "conexoes_implicitas": [""]
  },
  "pendencias": {
    "itens_urgentes": ["tarefa que precisa de atenção imediata"],
    "cuidados_potenciais": ["ajuda que pode ser oferecida proativamente"]
  },
  "frases_marcantes": [
    "o momento mais tocante, com forte expressão emocional, nas palavras do usuário"
  ]
}
```
""",
}

short_term_memory_prompt = SHORT_TERM_MEMORY_PROMPTS["pt_BR"]


def extract_json_data(json_code):
    start = json_code.find("```json")
    # 从start开始找到下一个```结束
    end = json_code.find("```", start + 1)
    # print("start:", start, "end:", end)
    if start == -1 or end == -1:
        try:
            jsonData = json.loads(json_code)
            return json_code
        except Exception as e:
            print("Error:", e)
        return ""
    jsonData = json_code[start + 7 : end]
    return jsonData


TAG = __name__


class MemoryProvider(MemoryProviderBase):
    def __init__(self, config, summary_memory):
        super().__init__(config)
        self.short_memory = ""
        self.save_to_file = True
        self.memory_path = get_project_dir() + "data/.memory.yaml"
        self.load_memory(summary_memory)

    def init_memory(
        self, role_id, llm, summary_memory=None, save_to_file=True, **kwargs
    ):
        super().init_memory(role_id, llm, **kwargs)
        self.save_to_file = save_to_file
        self.load_memory(summary_memory)

    def load_memory(self, summary_memory):
        # api获取到总结记忆后直接返回
        if summary_memory or not self.save_to_file:
            self.short_memory = summary_memory
            return

        all_memory = {}
        if os.path.exists(self.memory_path):
            with open(self.memory_path, "r", encoding="utf-8") as f:
                all_memory = yaml.safe_load(f) or {}
        if self.role_id in all_memory:
            self.short_memory = all_memory[self.role_id]

    def save_memory_to_file(self):
        all_memory = {}
        if os.path.exists(self.memory_path):
            with open(self.memory_path, "r", encoding="utf-8") as f:
                all_memory = yaml.safe_load(f) or {}
        all_memory[self.role_id] = self.short_memory
        with open(self.memory_path, "w", encoding="utf-8") as f:
            yaml.dump(all_memory, f, allow_unicode=True)

    async def save_memory(self, msgs, session_id=None):
        # 打印使用的模型信息
        model_info = getattr(self.llm, "model_name", str(self.llm.__class__.__name__))
        logger.bind(tag=TAG).debug(f"使用记忆保存模型: {model_info}")
        api_key = getattr(self.llm, "api_key", None)
        memory_key_msg = check_model_key("记忆总结专用LLM", api_key)
        if memory_key_msg:
            logger.bind(tag=TAG).error(memory_key_msg)
        if self.llm is None:
            logger.bind(tag=TAG).error("LLM is not set for memory provider")
            return None

        if len(msgs) < 2:
            return None

        msgStr = ""
        for msg in msgs:
            content = msg.content

            # Extract content from JSON format if present (for ASR with emotion/language tags)
            try:
                if content and content.strip().startswith("{") and content.strip().endswith("}"):
                    data = json.loads(content)
                    if "content" in data:
                        content = data["content"]
            except (json.JSONDecodeError, KeyError, TypeError):
                # If parsing fails, use original content
                pass

            if msg.role == "user":
                msgStr += f"User: {content}\n"
            elif msg.role == "assistant":
                msgStr += f"Assistant: {content}\n"
        if self.short_memory and len(self.short_memory) > 0:
            msgStr += "历史记忆：\n"
            msgStr += self.short_memory

        # 当前时间
        time_str = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime())
        msgStr += f"当前时间：{time_str}"

        if self.save_to_file:
            try:
                result = self.llm.response_no_stream(
                    short_term_memory_prompt,
                    msgStr,
                    max_tokens=2000,
                    temperature=0.2,
                )
                json_str = extract_json_data(result)
                json.loads(json_str)  # 检查json格式是否正确
                self.short_memory = json_str
                self.save_memory_to_file()
            except Exception as e:
                logger.bind(tag=TAG).error(f"Error in saving memory: {e}")
        else:
            # 当save_to_file为False时，调用Java端的聊天记录总结接口
            summary_id = session_id if session_id else self.role_id
            await generate_and_save_chat_summary(summary_id)
        logger.bind(tag=TAG).info(
            f"Save memory successful - Role: {self.role_id}, Session: {session_id}"
        )

        return self.short_memory

    async def query_memory(self, query: str) -> str:
        return self.short_memory
