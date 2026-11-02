/**
 * <img src="/api/artifacts/{id}/content"> — 后端 routes_artifacts.py:57 直链.
 * Editorial 风: figure + 直角边框 + figcaption mono caps 显示 FIG · {id 前缀}.
 */
interface Props {
  artifactId: string;
  alt?: string;
}

export function ArtifactImage({ artifactId, alt }: Props) {
  const url = `/api/artifacts/${encodeURIComponent(artifactId)}/content`;
  const shortId = artifactId.length > 8 ? artifactId.slice(0, 8) : artifactId;
  return (
    <figure className="my-3">
      <a
        href={url}
        target="_blank"
        rel="noopener noreferrer"
        className="block border border-rule hover:border-ink transition"
      >
        <img
          src={url}
          alt={alt ?? `artifact ${artifactId}`}
          className="max-w-full block"
          loading="lazy"
        />
      </a>
      <figcaption className="mt-1 font-mono text-[10px] tracking-caps uppercase text-ink-400">
        FIG · {shortId}
      </figcaption>
    </figure>
  );
}
