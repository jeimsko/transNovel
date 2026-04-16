import { NovelReaderScreen } from "@/features/saved-novels/components/novel-reader-screen";

type PageProps = {
  params: Promise<{
    ncode: string;
  }>;
};

export default async function NovelDetailPage({ params }: PageProps) {
  const resolvedParams = await params;
  return <NovelReaderScreen ncode={resolvedParams.ncode} />;
}
