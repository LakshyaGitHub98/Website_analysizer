"use client";

import {useState, type FormEvent} from "react";
import {Alert, AlertDescription} from "@/components/ui/alert";
import {AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent, AlertDialogDescription, AlertDialogFooter, AlertDialogHeader, AlertDialogTitle, AlertDialogTrigger} from "@/components/ui/alert-dialog";
import {Badge} from "@/components/ui/badge";
import {Button} from "@/components/ui/button";
import {Card, CardContent, CardHeader, CardTitle} from "@/components/ui/card";
import {Input} from "@/components/ui/input";
import {Label} from "@/components/ui/label";
import {api, date, message} from "@/lib/sitefolio";

type Slot = {slot: number; source: "panel" | "environment"; attempts: number; failures: number; status: string; cooldownUntil: number};
type Admin = {slots: Slot[]; canStore: boolean};
type Quota = {total_searches_left: number; searches_per_month?: number; this_month_usage?: number; plan_renewal_date?: string};
type Action = "save" | "remove" | "quota" | "reset" | "retry";
const endpoint = "/api/admin/ranking";

export default function RankingAdmin() {
  const [token, setToken] = useState("");
  const [admin, setAdmin] = useState<Admin | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [quotas, setQuotas] = useState<Record<number, Quota>>({});
  const headers = {Authorization: `Bearer ${token.trim()}`};

  async function refresh(event?: FormEvent<HTMLFormElement>) {
    event?.preventDefault();
    setBusy(true);
    setError("");
    setNotice("");
    try {
      setAdmin(await api<Admin>(endpoint, undefined, headers));
    } catch (error) {
      setError(message(error));
    } finally {
      setBusy(false);
    }
  }

  async function run(action: Action, slot: number, key?: string) {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const body = {action, slot, key};
      if (action === "quota") {
        const quota = await api<Quota>(endpoint, body, headers);
        setQuotas(previous => ({...previous, [slot]: quota}));
      } else {
        setAdmin(await api<Admin>(endpoint, body, headers));
        if (action === "save" || action === "remove") {
          setQuotas(previous => Object.fromEntries(Object.entries(previous).filter(([id]) => Number(id) !== slot)));
        }
      }
      setNotice(action === "quota" ? "Provider quota refreshed." : "Ranking settings updated.");
    } catch (error) {
      setError(message(error));
    } finally {
      setBusy(false);
    }
  }

  return <section className="mx-auto max-w-4xl space-y-5 py-8 sm:py-12" aria-labelledby="admin-title">
    <div className="flex flex-wrap items-center justify-between gap-3">
      <h1 id="admin-title" className="text-3xl">Ranking admin</h1>
      {admin && <div className="flex gap-2">
        <Button variant="outline" disabled={busy} onClick={() => void refresh()}>Refresh counts</Button>
        <Button variant="ghost" disabled={busy} onClick={() => {setAdmin(null); setToken(""); setQuotas({}); setNotice(""); setError("");}}>Lock panel</Button>
      </div>}
    </div>
    {error && <Alert role="alert" variant="destructive"><AlertDescription>{error}</AlertDescription></Alert>}
    {notice && <p role="status">{notice}</p>}
    {!admin ? <Card className="max-w-md"><CardContent>
      <form onSubmit={refresh} className="grid gap-3">
        <Label htmlFor="rank-admin-token">Admin token</Label>
        <Input id="rank-admin-token" type="password" autoComplete="off" required value={token} onChange={event => setToken(event.target.value)}/>
        <Button disabled={busy}>{busy ? "Unlocking…" : "Unlock panel"}</Button>
      </form>
    </CardContent></Card> : <>
      <p className="muted">Slots are tried in order. Request counts include each search results page Sitefolio requests. Provider quota is reported separately and can be shared across keys on the same account.</p>
      {!admin.canStore && <Alert><AlertDescription>Set RANK_KEY_ENCRYPTION on the server to enable saving keys here.</AlertDescription></Alert>}
      {[1, 2, 3].map(slot => {
        const info = admin.slots.find(item => item.slot === slot);
        const quota = quotas[slot];
        return <Card key={slot}>
          <CardHeader><CardTitle className="flex flex-wrap items-center gap-2">
            Slot {slot} <Badge variant="outline">{info ? (info.source === "panel" ? "Saved" : "Server environment") : "Empty"}</Badge>
          </CardTitle></CardHeader>
          <CardContent className="space-y-4">
            {info && <>
              <p>{info.attempts} requests · {info.failures} failed · {info.status}</p>
              {info.cooldownUntil * 1000 > Date.now() && <p className="muted">Paused until {date(info.cooldownUntil * 1000)}.</p>}
              {quota && <p>{quota.total_searches_left} provider searches remaining{quota.searches_per_month !== undefined && ` · ${quota.searches_per_month} monthly allowance`}{quota.plan_renewal_date && ` · Renews ${quota.plan_renewal_date}`}</p>}
              <div className="flex flex-wrap gap-2">
                <Button size="sm" variant="outline" disabled={busy} onClick={() => void run("quota", slot)}>Check provider quota</Button>
                {!!info.cooldownUntil && <Button size="sm" variant="outline" disabled={busy} onClick={() => void run("retry", slot)}>Clear pause</Button>}
                <ConfirmAction label="Reset counts" description="Clear Sitefolio's request and failure counts for this key. Provider credits are managed by SerpApi." disabled={busy} onConfirm={() => void run("reset", slot)}/>
                {info.source === "panel" && <ConfirmAction label="Remove key" description={slot === 1 ? "Remove this stored key. The server environment key, if present, will return to slot 1." : "Remove this stored key from the retry order."} disabled={busy} onConfirm={() => void run("remove", slot)}/>}
              </div>
            </>}
            <form className="flex flex-wrap items-end gap-2" onSubmit={event => {
              event.preventDefault();
              const form = event.currentTarget;
              const key = String(new FormData(form).get("key") ?? "");
              form.reset();
              void run("save", slot, key);
            }}>
              <div className="grid min-w-0 flex-1 basis-48 gap-2">
                <Label htmlFor={`rank-key-${slot}`}>{info ? "Replacement API key" : "SerpApi key"}</Label>
                <Input id={`rank-key-${slot}`} name="key" type="password" autoComplete="off" required minLength={24} maxLength={160} disabled={busy || !admin.canStore}/>
              </div>
              <Button disabled={busy || !admin.canStore}>{info ? "Replace key" : "Save key"}</Button>
            </form>
          </CardContent>
        </Card>;
      })}
    </>}
  </section>;
}

function ConfirmAction({label, description, disabled, onConfirm}: {label: string; description: string; disabled: boolean; onConfirm: () => void}) {
  return <AlertDialog>
    <AlertDialogTrigger asChild><Button variant="outline" size="sm" disabled={disabled}>{label}</Button></AlertDialogTrigger>
    <AlertDialogContent>
      <AlertDialogHeader><AlertDialogTitle>{label}?</AlertDialogTitle><AlertDialogDescription>{description}</AlertDialogDescription></AlertDialogHeader>
      <AlertDialogFooter><AlertDialogCancel>Cancel</AlertDialogCancel><AlertDialogAction onClick={onConfirm}>{label}</AlertDialogAction></AlertDialogFooter>
    </AlertDialogContent>
  </AlertDialog>;
}
