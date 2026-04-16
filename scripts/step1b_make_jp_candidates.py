
import json
import re
import urllib.request


OLLAMA_URL = "http://127.0.0.1:11434/api/generate"
MODEL = "qwen3:8b"



def extract_json(text: str):
    text = text.strip()

    text = re.sub(r"^```json\s*", "", text)
    text = re.sub(r"^```\s*", "", text)
    text = re.sub(r"\s*```$", "", text)

    match = re.search(r"(\{.*\}|\[.*\])", text, re.DOTALL)
    if match:
        text = match.group(1)

    return json.loads(text)


def ask_title_candidates(normalized_ko: str):
    prompt = f"""
당신의 역할은 일본 웹소설 검색용 제목 후보 생성기입니다.

입력된 한국어 제목을 보고
실존할 가능성이 높은 일본어 웹소설 제목 후보를 최대 3개 생성하세요.

중요 규칙:
- 절대로 일반 단어를 후보로 내지 마세요.
- 반드시 작품 제목처럼 보이는 문자열만 출력하세요.
- 입력이 애매하면 억지 추측하지 말고 빈 배열을 반환하세요.
- "상태이상", "이세계전생" 같은 일반 키워드 단독 출력 금지
- 설명 금지
- 반드시 JSON만 출력하세요.

형식:
{{
  "normalized_ko": "정규화된 한국어 제목",
  "candidates_jp": ["후보1", "후보2", "후보3"]
}}

입력:
{normalized_ko}
""".strip()

    payload = {
        "model": MODEL,
        "prompt": prompt,
        "stream": False,
    }

    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        OLLAMA_URL,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    with urllib.request.urlopen(req) as resp:
        body = resp.read().decode("utf-8")

    result = json.loads(body)
    response_text = result["response"]
    parsed = extract_json(response_text)
    return parsed

if __name__ == "__main__":
    normalized_ko = input("정규화된 한국어 제목 입력: ").strip()
    result = ask_title_candidates(normalized_ko)

    print("\n[일본어 후보 결과]")
    print(json.dumps(result, ensure_ascii=False, indent=2))

