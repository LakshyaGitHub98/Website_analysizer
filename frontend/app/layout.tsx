import type { Metadata } from "next";
import { ScanLine } from "lucide-react";
import { MainNav } from "@/components/main-nav";
import { Button } from "@/components/ui/button";
import "./globals.css";

export const metadata:Metadata={title:"Sitefolio | Website Analyzer",description:"Audit public pages and monitor the sites you care about."};
export default function Layout({children}:{children:React.ReactNode}) {
  return <html lang="en"><body><header className="top"><div className="frame top-inner">
    <Button asChild variant="ghost" className="brand"><a href="/"><ScanLine aria-hidden/>Sitefolio</a></Button>
    <MainNav/>
  </div></header><main className="frame">{children}</main></body></html>;
}
