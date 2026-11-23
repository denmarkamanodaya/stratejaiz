import { createContext, useContext } from "react";
import type { Meta } from "../services/api";

/** Image file names from /v1/meta; icons are served by the engine under /dd/ (Data Dragon, D-44/D-95). */
export interface Images {
  champions: Meta["champion_images"];
  items: Meta["item_images"];
  minimap: string;
}

export const EMPTY_IMAGES: Images = { champions: {}, items: {}, minimap: "" };
export const ImagesContext = createContext<Images>(EMPTY_IMAGES);

export const imagesFrom = (meta: Meta): Images =>
  ({ champions: meta.champion_images, items: meta.item_images, minimap: meta.minimap });

export const useImages = () => useContext(ImagesContext);

/** URL of a champion square under /dd/, or null when Data Dragon has no image for the name. */
export function useChampUrl(name: string): string | null {
  const file = useImages().champions[name]?.square;
  return file ? `/dd/champion/${file}` : null;
}

/** Bare champion image that fills its container (initials when there is no image). */
export function ChampImg({ name, locked = false }: { name: string; locked?: boolean }) {
  const url = useChampUrl(name);
  if (!url) return <span className="cimg missing" title={name}>{name.slice(0, 2)}</span>;
  return <img className={`cimg${locked ? " locked" : ""}`} src={url} alt={name} title={name} loading="lazy" />;
}

interface PortraitProps { name: string; side?: "us" | "them" | "none"; size?: number; locked?: boolean }

/** Champion portrait with a side-coloured border (blue us, red them). */
export function Portrait({ name, side = "us", size, locked = false }: PortraitProps) {
  const cls = side === "them" ? " t" : side === "none" ? " n0" : "";
  return (
    <span className={`chip-img${cls}`} style={size ? { width: size, height: size } : undefined}>
      <ChampImg name={name} locked={locked} />
    </span>
  );
}

/** Item icon; renders nothing when the item has no Data Dragon image. */
export function ItemIcon({ name, next = false }: { name: string; next?: boolean }) {
  const file = useImages().items[name];
  if (!file) return null;
  return (
    <span className={`it${next ? " next" : ""}`} title={next ? `Next: ${name}` : name}>
      <img src={`/dd/item/${file}`} alt={name} loading="lazy" />
    </span>
  );
}
