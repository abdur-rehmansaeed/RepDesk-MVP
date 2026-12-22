export default async function JoinPage({ params }: { params: Promise<{ gymCode: string }> }) {
  const { gymCode } = await params;
  return <h1>Join gym {gymCode}</h1>;
}
