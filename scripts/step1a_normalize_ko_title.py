import json
import re
import urllib.request

OLLAMA_URL =  "http://127.0.0.1:11434/api/generate"
MODEL = "qwen3:8b"

def extract_json(text: str):
    text = text.strip()

    # ```json .... ``` 제거
    text = re.sub(r"^```json\s*", "", text)
    text = re.sub(r"^```\s*", "", text)
    text = re.sub(r"\s*```$", "", text)

    #json 배열/객체 부분만 추출
    match = re.search(r"(\{.*\}|\[.*\])", text, re.DOTALL)
    if match:
        text = match.group(1)

    return json.loads(text)

def dedupe_keep_order(items):
    seen = set()
    result = []
    for item in items:
        if not isinstance(item, str):
            continue
        cleaned = item.strip()
        if not cleaned:
            continue
        if cleaned not in seen:
            seen.add(cleaned)
            result.append(cleaned)
    return result


def ask_normalized_ko_candidates(user_input: str):
    prompt = f"""
당신의 역할은 한국어 웹소설 제목 입력 정규화 후보 생성기입니다.

사용자가 입력한 한국어 제목, 별칭, 축약, 오타 가능성이 있는 문자열을 보고
검색에 사용할 수 있는 한국어 제목 후보를 최대 5개 만드세요.

중요 규칙:
- 일본어로 번역하지 마세요.
- 설명하지 마세요.
- 모르면 원문을 반드시 후보에 포함하세요.
- 억지 상상 금지
- 단일 정답을 확정하지 말고 후보 배열로 만드세요.
- 반드시 원문 입력값을 candidates 첫 번째 또는 초반 후보에 포함하세요.
- 반드시 JSON만 출력하세요.

형식:
{{
  "input_ko": "원래 입력",
  "normalized_ko_candidates": [
    "후보1",
    "후보2",
    "후보3"
  ]
}}


입력:
{user_input}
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

    candidates = parsed.get("normalized_ko_candidates", [])
    candidates = dedupe_keep_order([user_input] + candidates)

    return {
        "input_ko": user_input,
        "normalized_ko_candidates": candidates[:5],
    }


if __name__ == "__main__":
    user_input = input("한글 제목/별칭 입력: ").strip()
    result = ask_normalized_ko_candidates(user_input)
    
    print("\n[정규화 결과]")
    print(json.dumps(result, ensure_ascii=False, indent=2))
   
