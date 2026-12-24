import { Hero } from "@/components/site/hero";
import { FinalCta, HowItWorks, SecurityArchitecture } from "@/components/site/sections";

export default function Home() {
  return (
    <main className="flex flex-1 flex-col">
      <Hero />
      <HowItWorks />
      <SecurityArchitecture />
      <FinalCta />
    </main>
  );
}
