from google import genai
from google.genai import types

class LLMClient:
    # 기본 설정 
    def __init__(self, model: str = "gemini-2.0-flash", max_tokens: int = 1024):
        self.client = genai.Client()  # GEMINI_API_KEY 환경변수 자동 참조
        self.model = model
        self.max_tokens = max_tokens

    # 단순 텍스트 응답 
    def chat(self, messages: list[dict], system: str = None) -> str:
        # 1. 설정 
        config = types.GenerateContentConfig(
            max_output_tokens=self.max_tokens,  # 응답 최대 길이
            system_instruction=system,          # 역할 지정 (system prompt)
        )

        # 2. Gemini에 맞게 형식 변환
        contents = self._convert_messages(messages)

        # 3. Gemini API 호출
        response = self.client.models.generate_content(
            model=self.model,
            contents=contents,
            config=config,
        )

        # 4. 텍스트 반환 
        return response.text
    
    # Tool use가 필요한 경우
    def chat_with_tools(self, messages: list[dict], tools: list, system: str = None):
        config = types.GenerateContentConfig(
            max_output_tokens=self.max_tokens,
            system_instruction=system,
            tools=tools,
        )

        contents = self._convert_messages(messages)

        return self.client.models.generate_content(
            model=self.model,
            contents=contents,
            config=config,
        )
    
    # Gemini에 맞게 형식 변환
    def _convert_messages(self, messages: list[dict]) -> list:
        """{'role': 'user', 'content': '...'} 형식을 Gemini Content 형식으로 변환"""
        contents = []
        for msg in messages:
            role = "model" if msg["role"] == "assistant" else "user"
            contents.append(types.Content(
                role=role,
                parts=[types.Part(text=msg["content"])]
            ))
        return contents


# 싱글톤
_default_client = None

def get_llm_client() -> LLMClient:
    global _default_client
    if _default_client is None:
        _default_client = LLMClient()
    return _default_client