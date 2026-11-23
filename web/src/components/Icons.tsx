import { createContext, useContext } from "react";
import type { Meta } from "../services/api";

/** Image file names from /v1/meta; icons are served by the engine under /dd/ (Data Dragon, D-44). */
export interface Images {
  champions: Meta["champion_images"];
  items: Meta["item_images"];
  minimap: string;
}

export const ImagesContext = createContext<Images>({ champions: {}, items: {}, minimap: "" });

export const imagesFrom = (meta: Meta): Images =>
  ({ champions: meta.champion_images, items: meta.item_images, minimap: meta.minimap });

export const useImages = () => useContext(ImagesContext);

interface IconProps { name: string; size?: number; locked?: boolean; title?: string }

/** Champion square; falls back to the initials when the name has no Data Dragon image. */
export function ChampIcon({ name, size = 28, locked = false, title }: IconProps) {
  const file = useImages().champions[name]?.square;
  const cls = `icon champ${locked ? " locked" : ""}`;
  if (!file) return <span className={`${cls} missing`} style={{ width: size, height: size }} title={title ?? name}>{name.slice(0, 2)}</span>;
  return <img className={cls} src={`/dd/champion/${file}`} alt="" width={size} height={size} title={title ?? name} loading="lazy" />;
}

/** Item icon; renders nothing when the item has no Data Dragon image. */
export function ItemIcon({ name, size = 24, title }: IconProps) {
  const file = useImages().items[name];
  if (!file) return null;
  return <img className="icon item-icon" src={`/dd/item/${file}`} alt="" width={size} height={size} title={title ?? name} loading="lazy" />;
}
