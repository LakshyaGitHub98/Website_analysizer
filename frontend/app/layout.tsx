import type { Metadata } from "next";
import { ScanLine, LayoutDashboard, ScanSearch } from "lucide-react";
import { Button } from "@/components/ui/button";
import "./globals.css";

export const metadata:Metadata={title:"Sitefolio | Website Analyzer",description:"Audit public pages and monitor the sites you care about."};
export default function Layout({children}:{children:React.ReactNode}) {
  return <html lang="en"><body><header className="top"><div className="frame top-inner">
    <Button asChild variant="ghost" className="brand"><a href="/"><ScanLine aria-hidden/>Sitefolio</a></Button>
    <nav aria-label="Main navigation"><Button asChild variant="ghost"><a href="/"><ScanSearch/>Analyzer</a></Button><Button asChild variant="outline"><a href="/workspace/"><LayoutDashboard/>Workspace</a></Button></nav>
  </div></header><main className="frame">{children}</main><footer className="frame">Sitefolio <span>Website analysis &amp; monitoring</span></footer></body></html>;
}
