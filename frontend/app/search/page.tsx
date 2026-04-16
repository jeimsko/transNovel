import { TitleSearchScreen } from "@/features/title-search";

type SearchPageProps = {
  searchParams: Promise<{
    mode?: string;
  }>;
};

export default async function SearchPage({ searchParams }: SearchPageProps) {
  const resolvedSearchParams = await searchParams;
  const searchTarget = resolvedSearchParams.mode === "manga" ? "manga" : "novel";

  return <TitleSearchScreen searchTarget={searchTarget} />;
}
