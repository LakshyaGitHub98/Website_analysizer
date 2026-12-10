"use client";

import {useState, type FormEvent} from "react";
import {ArrowUpRight, LoaderCircle, Search} from "lucide-react";
import {Alert, AlertDescription, AlertTitle} from "@/components/ui/alert";
import {Button} from "@/components/ui/button";
import {Input} from "@/components/ui/input";
import {Label} from "@/components/ui/label";
import {NativeSelect, NativeSelectOption} from "@/components/ui/native-select";
import {api, message} from "@/lib/sitefolio";

const countries = {in: "India", us: "United States", gb: "United Kingdom", ca: "Canada", au: "Australia"};
type Country = keyof typeof countries;
type Device = "desktop" | "mobile";
type RankResult = {
  domain: string;
  keyword: string;
  country: Country;
  device: Device;
  pagesChecked: number;
  resultsChecked: number;
  match: {position: number; page: number; url: string; title: string} | null;
};

export function RankLookup({url}: {url: string}) {
  const [keyword, setKeyword] = useState("");
  const [country, setCountry] = useState<Country>("in");
  const [device, setDevice] = useState<Device>("desktop");
  const [result, setResult] = useState<RankResult | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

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
      setResult(await api<RankResult>("/api/keyword-rank", {url: url.trim(), keyword: keyword.trim(), country, device}));
    } catch (error) {
      setError(message(error));
    } finally {
      setBusy(false);
    }
  }

  return <section aria-labelledby="rank-title" className="mt-7 space-y-4 border-t pt-5">
    <h2 id="rank-title" className="text-xl">Google keyword ranking</h2>
    <form onSubmit={checkRank} className="space-y-3">
      <Label htmlFor="rank-keyword">Keyword or phrase</Label>
      <Input id="rank-keyword" className="mt-2" placeholder="e.g. handmade leather bags" maxLength={150} required value={keyword} onChange={event => setKeyword(event.target.value)}/>
      <div className="flex flex-wrap items-end gap-3">
        <div className="grid gap-2">
          <Label htmlFor="rank-country">Country</Label>
          <NativeSelect id="rank-country" value={country} onChange={event => setCountry(event.target.value as Country)}>
            {Object.entries(countries).map(([code, name]) => <NativeSelectOption key={code} value={code}>{name}</NativeSelectOption>)}
          </NativeSelect>
        </div>
        <div className="grid gap-2">
          <Label htmlFor="rank-device">Device</Label>
          <NativeSelect id="rank-device" value={device} onChange={event => setDevice(event.target.value as Device)}>
            <NativeSelectOption value="desktop">Desktop</NativeSelectOption>
            <NativeSelectOption value="mobile">Mobile</NativeSelectOption>
          </NativeSelect>
        </div>
        <Button variant="outline" disabled={busy}>
          {busy ? <LoaderCircle className="animate-spin motion-reduce:animate-none"/> : <Search/>}
          {busy ? "Checking Google…" : "Check ranking"}
        </Button>
      </div>
    </form>
    {error && <Alert role="alert" variant="destructive"><AlertDescription>{error}</AlertDescription></Alert>}
    {result && <Alert role="status" className="whitespace-normal break-words">
      <AlertTitle className="text-base">
        {result.match ? `Organic position #${result.match.position} · Google page ${result.match.page}` : "Website not found in the results checked"}
      </AlertTitle>
      <AlertDescription>
        <p>{result.domain} · “{result.keyword}” · {countries[result.country]} · {result.device}</p>
        {result.match ? <a className="inline-flex max-w-full items-start gap-1 underline" href={result.match.url} target="_blank" rel="noopener noreferrer">
          <span className="min-w-0 break-all">{result.match.url}</span><ArrowUpRight className="size-4 shrink-0"/>
        </a> : <p>Checked {result.resultsChecked} organic results across {result.pagesChecked} Google {result.pagesChecked === 1 ? "page" : "pages"}.</p>}
      </AlertDescription>
    </Alert>}
  </section>;
}
