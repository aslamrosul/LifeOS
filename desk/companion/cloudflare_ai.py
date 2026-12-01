"""Cloudflare Workers AI Client (Fallback Provider untuk Bluey Companion).

Menyediakan integrasi opsional dengan Cloudflare Workers AI menggunakan model
@cf/meta/llama-3-8b-instruct sebagai cadangan jika kuota Google Gemini habis.
Konfigurasi via environment variable CLOUDFLARE_ACCOUNT_ID dan CLOUDFLARE_API_TOKEN.
"""

import json
import os
import urllib.request
from typing import Optional


def get_cloudflare_reply(
    query: str,
    system_prompt: str = "Kamu adalah Bluey, asisten desktop imut dan cerdas. Jawab singkat dan ramah dalam Bahasa Indonesia.",
) -> Optional[str]:
    """Mengirim query ke Cloudflare Workers AI jika kredensial tersedia."""
    account_id = os.environ.get("CLOUDFLARE_ACCOUNT_ID", "").strip()
    api_token = os.environ.get("CLOUDFLARE_API_TOKEN", "").strip()

    if not account_id or not api_token:
        return None

    model = "@cf/meta/llama-3-8b-instruct"
    url = f"https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run/{model}"

    payload = {
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": query},
        ],
        "max_tokens": 150,
    }

    try:
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {api_token}",
                "Content-Type": "application/json",
            },
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            if data.get("success"):
                response_text = data.get("result", {}).get("response", "")
                return response_text.strip()
    except Exception as e:
        print(f"[Cloudflare AI] Warning: {e}")

    return None
