"use client";

import {useRef, useState} from "react";
import {Accordion, AccordionContent, AccordionItem, AccordionTrigger} from "@/components/ui/accordion";
import {Button} from "@/components/ui/button";
import {Input} from "@/components/ui/input";
import {Label} from "@/components/ui/label";
import {NativeSelect, NativeSelectOption} from "@/components/ui/native-select";
import {Textarea} from "@/components/ui/textarea";
import {parseKeywordRankings, type KeywordRanking} from "@/lib/keyword-rankings";

const PAGE_SIZE = 20;
const number = new Intl.NumberFormat(undefined, {maximumFractionDigits: 2});

export function KeywordRankings({projectId}: {projectId: string}) {
  const [snapshot, setSnapshot] = useState<{name: string; rows: KeywordRanking[]} | null>(null);
  const [keywords, setKeywords] = useState("");
  const [sort, setSort] = useState("position");
  const [page, setPage] = useState(0);
  const [error, setError] = useState("");
  const importId = useRef(0);

  async function importFile(file: File) {
    const id = ++importId.current;
    setError("");
    try {
      if (!/\.csv$/i.test(file.name) || file.size > 2 * 1024 * 1024) {
        throw new Error("Choose a CSV file of 2 MB or less.");
      }
      const rows = parseKeywordRankings(await file.text());
      if (id !== importId.current) return;
      setSnapshot({name: file.name, rows});
      setPage(0);
    } catch (cause) {
      if (id === importId.current) setError(cause instanceof Error ? cause.message : "Could not read the CSV.");
    }
  }

  const terms = keywords.toLowerCase().split("\n").map(term => term.trim()).filter(Boolean);
  const matches = snapshot?.rows.filter(row => {
    const query = row.keyword.toLowerCase();
    return !terms.length || terms.some(term => query.includes(term));
  }) ?? [];
  matches.sort((left, right) => {
    if (sort === "clicks") return right.clicks - left.clicks;
    if (sort === "impressions") return right.impressions - left.impressions;
    return (left.position ?? Infinity) - (right.position ?? Infinity) || left.keyword.localeCompare(right.keyword);
  });
  const offset = page * PAGE_SIZE;
  const id = `rankings-${projectId}`;

  return (
    <Accordion type="single" collapsible>
      <AccordionItem value="keywords">
        <AccordionTrigger>SEO keyword rankings</AccordionTrigger>
        <AccordionContent className="stack">
          <p>In Google Search Console, select this site and export <strong>Performance → Search results</strong> as CSV. Unzip the download and import the English <strong>Queries.csv</strong>.</p>
          <p className="muted">Positions are averages for the date range and filters in your export. The file stays in this browser tab. Import a fresh export to update the results.</p>
          <div className="field short">
            <Label htmlFor={id}>Import Search Console queries</Label>
            <Input id={id} type="file" accept=".csv,text/csv" onChange={event => {
              const file = event.currentTarget.files?.[0];
              event.currentTarget.value = "";
              if (file) void importFile(file);
            }}/>
          </div>
          {error && <p role="alert" className="text-destructive">{error}</p>}
          {snapshot && <>
            <p className="muted">{snapshot.name} · {number.format(snapshot.rows.length)} queries</p>
            <div className="grid gap-4 sm:grid-cols-[minmax(0,1fr)_auto]">
              <div className="field">
                <Label htmlFor={id + "-terms"}>Keywords to find</Label>
                <Textarea id={id + "-terms"} rows={2} maxLength={1000} placeholder="One keyword or phrase per line"
                  value={keywords} onChange={event => {setKeywords(event.target.value); setPage(0);}}/>
              </div>
              <div className="field content-start">
                <Label htmlFor={id + "-sort"}>Sort by</Label>
                <NativeSelect id={id + "-sort"} value={sort} onChange={event => {setSort(event.target.value); setPage(0);}}>
                  <NativeSelectOption value="position">Best average position</NativeSelectOption>
                  <NativeSelectOption value="clicks">Most clicks</NativeSelectOption>
                  <NativeSelectOption value="impressions">Most impressions</NativeSelectOption>
                </NativeSelect>
              </div>
            </div>
            <p role="status" className="muted">{matches.length
              ? `Showing ${offset + 1}–${Math.min(offset + PAGE_SIZE, matches.length)} of ${matches.length} matching queries`
              : "No matching queries in this export."}</p>
            {!!matches.length && <div className="overflow-x-auto">
              <table className="w-full text-left">
                <caption className="sr-only">Search Console keyword rankings</caption>
                <thead className="border-b">
                  <tr>
                    <th scope="col" className="py-2 pr-4">Keyword</th>
                    <th scope="col" className="px-2 text-right">Avg. position</th>
                    <th scope="col" className="px-2 text-right">Clicks</th>
                    <th scope="col" className="px-2 text-right">Impressions</th>
                  </tr>
                </thead>
                <tbody>{matches.slice(offset, offset + PAGE_SIZE).map((row, index) =>
                  <tr className="border-b" key={offset + index}>
                    <th scope="row" className="py-2 pr-4 font-medium">{row.keyword}</th>
                    <td className="px-2 text-right tabular-nums">{row.position === null ? "—" : number.format(row.position)}</td>
                    <td className="px-2 text-right tabular-nums">{number.format(row.clicks)}</td>
                    <td className="px-2 text-right tabular-nums">{number.format(row.impressions)}</td>
                  </tr>
                )}</tbody>
              </table>
            </div>}
            {matches.length > PAGE_SIZE && <div className="line">
              <Button variant="outline" size="sm" disabled={!page} onClick={() => setPage(previous => previous - 1)}>Previous</Button>
              <Button variant="outline" size="sm" disabled={offset + PAGE_SIZE >= matches.length} onClick={() => setPage(previous => previous + 1)}>Next</Button>
            </div>}
          </>}
        </AccordionContent>
      </AccordionItem>
    </Accordion>
  );
}
