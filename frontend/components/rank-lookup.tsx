"use client";

import {useState, type FormEvent} from "react";
import {ArrowUpRight, LoaderCircle, Search} from "lucide-react";
import {Accordion, AccordionContent, AccordionItem, AccordionTrigger} from "@/components/ui/accordion";
import {Alert, AlertDescription, AlertTitle} from "@/components/ui/alert";
import {Button} from "@/components/ui/button";
import {Input} from "@/components/ui/input";
import {Label} from "@/components/ui/label";
import {NativeSelect, NativeSelectOption} from "@/components/ui/native-select";
import {api, message} from "@/lib/sitefolio";

const countries = {in: "India", us: "United States", gb: "United Kingdom", ca: "Canada", au: "Australia"};
type Country = keyof typeof countries;
type Device = "desktop" | "mobile";
const engines = {google: "Google", brave: "Brave Search"};
type Engine = keyof typeof engines;
type RankResult = {
  domain: string;
  keyword: string;
  country: Country;
  device: Device | null;
  engine: Engine;
  location: string;
  pagesChecked: number;
  resultsChecked: number;
  domainsChecked: number;
  firstResults: {url: string | null; title: string}[];
  match: {position: number; page: number; url: string | null; title: string} | null;
};

export function RankLookup({url}: {url: string}) {
  const [keyword, setKeyword] = useState("");
  const [country, setCountry] = useState<Country>("in");
  const [device, setDevice] = useState<Device>("desktop");
  const [engine, setEngine] = useState<Engine>("google");
  const [location, setLocation] = useState("");
  const [result, setResult] = useState<RankResult | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const incomplete = result && result.domainsChecked < result.resultsChecked;
  const browserSearch = result && (result.engine === "google"
    ? `https://www.google.com/search?${new URLSearchParams({q: result.keyword, gl: result.country})}`
    : `https://search.brave.com/search?${new URLSearchParams({q: result.keyword, country: result.country})}`);

  async function checkRank(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    setResult(null);
    setError("");
    if (!url.trim()) {
      setError("Enter your website address above, then check the ranking.");
      document.getElementById("url")?.focus();
      return;
    }
    setBusy(true);
    try {
      setResult(await api<RankResult>("/api/keyword-rank", {
        url: url.trim(), keyword: keyword.trim(), country, device, engine, location: location.trim(),
      }));
    } catch (error) {
      setError(error instanceof TypeError || error instanceof SyntaxError ? "Ranking is temporarily unavailable. Please try again later." : message(error));
    } finally {
      setBusy(false);
    }
  }

  return <section aria-labelledby="rank-title" className="mt-7 space-y-4 border-t pt-5">
    <h2 id="rank-title" className="text-xl">Keyword ranking</h2>
    <form onSubmit={checkRank} className="space-y-3">
      <Label htmlFor="rank-keyword">Keyword or phrase</Label>
      <Input id="rank-keyword" className="mt-2" placeholder="e.g. handmade leather bags" maxLength={150} required value={keyword} onChange={event => setKeyword(event.target.value)}/>
      <div className="flex flex-wrap items-end gap-3">
        <div className="grid gap-2">
          <Label htmlFor="rank-engine">Search engine</Label>
          <NativeSelect id="rank-engine" value={engine} onChange={event => setEngine(event.target.value as Engine)}>
            {Object.entries(engines).map(([code, name]) => <NativeSelectOption key={code} value={code}>{name}</NativeSelectOption>)}
          </NativeSelect>
        </div>
        <div className="grid gap-2">
          <Label htmlFor="rank-country">Country</Label>
          <NativeSelect id="rank-country" value={country} onChange={event => setCountry(event.target.value as Country)}>
            {Object.entries(countries).map(([code, name]) => <NativeSelectOption key={code} value={code}>{name}</NativeSelectOption>)}
          </NativeSelect>
        </div>
        {engine === "google" && <div className="grid gap-2">
          <Label htmlFor="rank-device">Device</Label>
          <NativeSelect id="rank-device" value={device} onChange={event => setDevice(event.target.value as Device)}>
            <NativeSelectOption value="desktop">Desktop</NativeSelectOption>
            <NativeSelectOption value="mobile">Mobile</NativeSelectOption>
          </NativeSelect>
        </div>}
      </div>
      <div className="flex flex-wrap items-end gap-3">
        <div className="grid min-w-0 flex-1 basis-52 gap-2">
          <Label htmlFor="rank-location">City or region (optional)</Label>
          <Input id="rank-location" placeholder={`Default: ${countries[country]}`} maxLength={120} value={location} onChange={event => setLocation(event.target.value)}/>
        </div>
        <Button variant="outline" disabled={busy}>
          {busy ? <LoaderCircle className="animate-spin motion-reduce:animate-none"/> : <Search/>}
          {busy ? "Checking ranking…" : "Check ranking"}
        </Button>
      </div>
    </form>
    {error && <Alert role="alert" variant="destructive"><AlertDescription>{error}</AlertDescription></Alert>}
    {result && <Alert role="status" className="whitespace-normal break-words">
      <AlertTitle className="text-base">
        {result.match ? `Organic position #${result.match.position} · ${engines[result.engine]} page ${result.match.page}` : incomplete ? "Ranking could not be confirmed" : "Outside the results checked"}
      </AlertTitle>
      <AlertDescription>
        <p>{[result.domain, `“${result.keyword}”`, engines[result.engine], result.location || `${countries[result.country]} (country-level)`, result.device].filter(Boolean).join(" · ")}</p>
        {result.match ? (result.match.url ? <a className="inline-flex max-w-full items-start gap-1 underline" href={result.match.url} target="_blank" rel="noopener noreferrer">
          <span className="min-w-0 break-all">{result.match.url}</span><ArrowUpRight className="size-4 shrink-0"/>
        </a> : <p>{result.match.title}. Exact page URL unavailable.</p>) : <>
          <p>Checked {result.resultsChecked} organic results across the first {result.pagesChecked} {result.pagesChecked === 1 ? "page" : "pages"}. Results in your browser may vary with your location and settings.</p>
          {incomplete && <p>Only {result.domainsChecked} results included a readable destination domain.</p>}
        </>}
        {browserSearch && <a className="inline-flex items-center gap-1 underline" href={browserSearch} target="_blank" rel="noopener noreferrer">
          Compare in {engines[result.engine]} <ArrowUpRight className="size-4" aria-hidden="true"/>
        </a>}
      </AlertDescription>
    </Alert>}
    {result && !result.match && !!result.firstResults?.length && <Accordion type="single" collapsible>
      <AccordionItem value="checked-results">
        <AccordionTrigger>See top results checked</AccordionTrigger>
        <AccordionContent>
          <ol className="list-decimal space-y-2 pl-5">
            {result.firstResults.map(({url, title}, index) => <li key={`${url}-${index}`}>
              {url ? <a href={url} target="_blank" rel="noopener noreferrer" className="break-words underline">{title}</a> : title}
            </li>)}
          </ol>
        </AccordionContent>
      </AccordionItem>
    </Accordion>}
  </section>;
}
