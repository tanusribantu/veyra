import React, { useState, useEffect } from 'react'
import GarmentSvg from './GarmentSvg'

/**
 * GarmentVisual — Displays either a real garment photo (with cut-out / background removal)
 * or gracefully falls back to the architectural GarmentSvg illustration.
 */
export default function GarmentVisual({
  item,
  imageUrl,
  category = 'top',
  slot = 'top',
  primaryColor = 'navy',
  silhouette = 'regular',
  size = 180,
  className = '',
  alt,
  style = {},
}) {
  const [hasError, setHasError] = useState(false)

  // Resolve props from item object if provided (prefer thumb_url over full image_url)
  const resolvedUrl = imageUrl || item?.thumb_url || item?.image_url || null
  const resolvedCategory = item?.category || category
  const resolvedSlot = item?.slot || slot
  const resolvedColor = item?.primary_color || item?.color || primaryColor
  const resolvedSilhouette = item?.silhouette || silhouette
  const resolvedImgAlt = alt || item?.name || `${resolvedColor} ${resolvedCategory}`
  const resolvedSvgLabel = alt || `${resolvedColor} ${resolvedCategory}`

  useEffect(() => {
    // Reset error state if url changes
    setHasError(false)
  }, [resolvedUrl])

  if (resolvedUrl && !hasError) {
    return (
      <img
        src={resolvedUrl}
        alt={resolvedImgAlt}
        className={`garment-real-photo ${className}`}
        style={{
          width: 'auto',
          height: 'auto',
          maxWidth: size ? `${size}px` : '100%',
          maxHeight: size ? `${Math.round(size * 1.15)}px` : '100%',
          objectFit: 'contain',
          filter: 'drop-shadow(0 4px 12px rgba(28, 27, 25, 0.08))',
          transition: 'transform 0.3s cubic-bezier(0.16, 1, 0.3, 1)',
          ...style,
        }}
        onError={() => setHasError(true)}
        loading="lazy"
      />
    )
  }

  return (
    <GarmentSvg
      category={resolvedCategory}
      slot={resolvedSlot}
      primaryColor={resolvedColor}
      silhouette={resolvedSilhouette}
      size={size}
      className={className}
      ariaLabel={resolvedSvgLabel}
    />
  )
}
