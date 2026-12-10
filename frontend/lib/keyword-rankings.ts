export type KeywordRanking = {
  keyword: string;
  position: number | null;
  clicks: number;
  impressions: number;
};

function csvRows(source: string): string[][] {
  const rows: string[][] = [];
  let row: string[] = [];
  let value = "";
  let quoted = false;
  let closed = false;

  for (let index = 0; index < source.length; index++) {
    const char = source[index];
    if (quoted) {
      if (char !== '"') value += char;
      else if (source[index + 1] === '"') {
        value += '"';
        index++;
      } else {
        quoted = false;
        closed = true;
      }
    } else if (char === "," || char === "\r" || char === "\n") {
      row.push(value);
      value = "";
      closed = false;
      if (char !== ",") {
        if (char === "\r" && source[index + 1] === "\n") index++;
        if (row.some(cell => cell.trim())) rows.push(row);
        row = [];
      }
    } else if (char === '"' && !value && !closed) {
      quoted = true;
    } else if (char === '"' || closed) {
      throw new Error("The CSV has an invalid quoted field.");
    } else {
      value += char;
    }
  }
  if (quoted) throw new Error("The CSV has an unfinished quoted field.");
  row.push(value);
  if (row.some(cell => cell.trim())) rows.push(row);
  return rows;
}

export function parseKeywordRankings(source: string): KeywordRanking[] {
  const [header = [], ...rows] = csvRows(source.replace(/^\uFEFF/, ""));
  const columns = header.map(cell => cell.trim().toLowerCase());
  const query = columns.findIndex(cell => ["top queries", "query", "queries"].includes(cell));
  const position = columns.findIndex(cell => ["position", "average position"].includes(cell));
  const clicks = columns.indexOf("clicks");
  const impressions = columns.indexOf("impressions");
  if ([query, position, clicks, impressions].some(index => index < 0)) {
    throw new Error("Choose the English Queries.csv export with Position, Clicks and Impressions columns.");
  }

  return rows.map((row, index) => {
    const keyword = row[query]?.trim();
    const rankText = row[position]?.trim() ?? "";
    const rank = rankText ? Number(rankText) : 0;
    const clickCount = Number(row[clicks]?.trim());
    const impressionCount = Number(row[impressions]?.trim());
    if (!keyword || !row[clicks]?.trim() || !row[impressions]?.trim() ||
        !Number.isSafeInteger(clickCount) || clickCount < 0 ||
        !Number.isSafeInteger(impressionCount) || impressionCount < 0 ||
        !Number.isFinite(rank) || (rank !== 0 && rank < 1)) {
      throw new Error(`Invalid query or metric in data row ${index + 1}.`);
    }
    return {keyword, position: rank || null, clicks: clickCount, impressions: impressionCount};
  });
}
