const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

async function readJson(response) {
  if (!response.ok) {
    const detail = await response.text();
    throw new Error(detail || `Request failed (${response.status})`);
  }
  return response.json();
}

export async function askQuestion(question, asOf) {
  const response = await fetch(`${API_URL}/ask`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      question,
      as_of: `${asOf}T23:59:59.000Z`,
    }),
  });
  return readJson(response);
}

export async function fetchLeaderboard(asOf) {
  const response = await fetch(
    `${API_URL}/sources/leaderboard?as_of=${encodeURIComponent(asOf)}`,
  );
  return readJson(response);
}

export async function fetchPlayer(playerId, asOf) {
  const response = await fetch(
    `${API_URL}/players/${encodeURIComponent(playerId)}?as_of=${encodeURIComponent(asOf)}`,
  );
  if (response.status === 404) {
    return null;
  }
  return readJson(response);
}
