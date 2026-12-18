import React, { useState, useRef } from 'react'
import { X, UploadCloud, Camera, Check, RefreshCw, Lock, AlertCircle, Sparkles } from 'lucide-react'
import GarmentSvg from './GarmentSvg'
import { api } from '../services/api'
import { useToast } from './Toast'

const QUICK_COLORS = [
  'white',
  'black',
  'charcoal',
  'navy',
  'blue',
  'beige',
  'camel',
  'cream',
  'khaki',
  'olive',
  'burgundy',
  'terracotta',
  'denim',
]

const CATEGORIES = [
  { id: 'shirt', label: 'Tailored Shirt', slot: 'top' },
  { id: 't-shirt', label: 'T-Shirt / Polo', slot: 'top' },
  { id: 'kurta', label: 'Kurta / Bandhgala', slot: 'top' },
  { id: 'kurti', label: 'Kurti / Tunic', slot: 'top' },
  { id: 'blouse', label: 'Blouse / Top', slot: 'top' },
  { id: 'sweater', label: 'Knit / Sweater', slot: 'top' },
  { id: 'jacket', label: 'Jacket / Blazer', slot: 'top' },
  { id: 'dress', label: 'Dress / Gown', slot: 'top' },
  { id: 'saree', label: 'Saree / Draped Garment', slot: 'top' },
  { id: 'trousers', label: 'Trousers / Slacks', slot: 'bottom' },
  { id: 'chinos', label: 'Chinos', slot: 'bottom' },
  { id: 'jeans', label: 'Denim Jeans', slot: 'bottom' },
  { id: 'skirt', label: 'Skirt / Maxi', slot: 'bottom' },
  { id: 'sneakers', label: 'Sneakers', slot: 'footwear' },
  { id: 'loafers', label: 'Loafers / Oxfords', slot: 'footwear' },
  { id: 'boots', label: 'Boots', slot: 'footwear' },
  { id: 'accessory', label: 'Accessory Piece', slot: 'accessory' },
]

const LANE_CATEGORY_SUGGESTIONS = {
  menswear: ['shirt', 't-shirt', 'jacket', 'sweater', 'kurta', 'trousers', 'chinos', 'jeans', 'sneakers', 'loafers', 'boots', 'accessory'],
  womenswear: ['blouse', 'dress', 'saree', 'skirt', 'kurti', 'shirt', 't-shirt', 'sweater', 'jacket', 'trousers', 'jeans', 'sneakers', 'loafers', 'boots', 'accessory'],
  mixed: ['shirt', 'blouse', 'kurta', 'kurti', 'dress', 'saree', 'jacket', 'sweater', 't-shirt', 'trousers', 'chinos', 'jeans', 'skirt', 'sneakers', 'loafers', 'boots', 'accessory'],
  prefer_not_to_say: ['shirt', 't-shirt', 'kurta', 'kurti', 'blouse', 'dress', 'saree', 'sweater', 'jacket', 'trousers', 'chinos', 'jeans', 'skirt', 'sneakers', 'loafers', 'boots', 'accessory'],
}

const LANE_SILHOUETTE_SUGGESTIONS = {
  menswear: ['straight', 'fitted', 'relaxed'],
  womenswear: ['flowy', 'fitted', 'relaxed', 'wide_leg', 'cropped', 'straight'],
  mixed: ['straight', 'relaxed', 'fitted', 'flowy', 'wide_leg', 'cropped'],
  prefer_not_to_say: ['straight', 'relaxed', 'fitted', 'flowy', 'wide_leg', 'cropped'],
}

const SILHOUETTES = [
  { id: 'fitted', label: 'Fitted' },
  { id: 'straight', label: 'Straight' },
  { id: 'relaxed', label: 'Relaxed' },
  { id: 'wide_leg', label: 'Wide Leg' },
  { id: 'cropped', label: 'Cropped' },
  { id: 'flowy', label: 'Flowy' },
]

const NECKLINES = [
  { id: 'crew', label: 'Crew Neck' },
  { id: 'v_neck', label: 'V-Neck' },
  { id: 'collared', label: 'Collared' },
  { id: 'scoop', label: 'Scoop' },
  { id: 'boat', label: 'Boat Neck' },
  { id: 'none', label: 'None / Footwear' },
]

const LENGTHS = [
  { id: 'short', label: 'Short' },
  { id: 'regular', label: 'Regular' },
  { id: 'long', label: 'Long' },
]

const PATTERNS = [
  { id: 'solid', label: 'Solid' },
  { id: 'striped', label: 'Striped' },
  { id: 'plaid', label: 'Plaid' },
  { id: 'checkered', label: 'Checkered' },
  { id: 'graphic', label: 'Graphic' },
  { id: 'floral', label: 'Floral' },
]

const ACCESSORY_TYPES = [
  { id: 'watch', label: 'Watch / Timepiece' },
  { id: 'belt', label: 'Leather Belt' },
  { id: 'bag', label: 'Tote / Bag' },
  { id: 'scarf', label: 'Silk / Wool Scarf' },
  { id: 'glasses', label: 'Eyewear' },
  { id: 'hat', label: 'Hat' },
  { id: 'necklace', label: 'Necklace' },
  { id: 'earrings', label: 'Earrings' },
  { id: 'other', label: 'Other Accent' },
]

export default function WardrobeItemModal({ isOpen, onClose, onItemSaved, initialItem = null, stylingLane = null }) {
  const { addToast } = useToast()
  const isEditing = Boolean(initialItem)
  const fileInputRef = useRef(null)

  const [form, setForm] = useState(() => ({
    name: initialItem?.name || '',
    category: initialItem?.category || 'shirt',
    slot: initialItem?.slot || 'top',
    primary_color: initialItem?.color || initialItem?.primary_color || 'navy',
    secondary_color: initialItem?.secondary_color || '',
    formality: initialItem?.formality || 2,
    silhouette: initialItem?.silhouette || 'straight',
    neckline: initialItem?.neckline || 'collared',
    length: initialItem?.length || 'regular',
    accessory_type: initialItem?.accessory_type || '',
    fit: initialItem?.fit || 'regular',
    pattern: initialItem?.pattern || 'solid',
  }))

  const [photoData, setPhotoData] = useState(() => ({
    image_path: initialItem?.image_path || null,
    image_thumb_path: initialItem?.image_thumb_path || null,
    image_url: initialItem?.image_url || null,
    thumb_url: initialItem?.thumb_url || null,
    suggested_tags: initialItem?.suggested_tags || null,
    tagging_metadata: initialItem?.tagging_metadata || null,
  }))

  const [isProcessingPhoto, setIsProcessingPhoto] = useState(false)
  const [lowConfidenceFields, setLowConfidenceFields] = useState({})
  const [uploadError, setUploadError] = useState(null)
  const [isDragging, setIsDragging] = useState(false)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [errorMsg, setErrorMsg] = useState(null)

  const suggestedCategoryIds = LANE_CATEGORY_SUGGESTIONS[stylingLane] || []
  const suggestedSilhouettes = LANE_SILHOUETTE_SUGGESTIONS[stylingLane] || []

  const displayedCategories = [...CATEGORIES].sort((a, b) => {
    if (stylingLane === 'menswear' || stylingLane === 'womenswear') {
      const aSug = suggestedCategoryIds.includes(a.id)
      const bSug = suggestedCategoryIds.includes(b.id)
      if (aSug && !bSug) return -1
      if (!aSug && bSug) return 1
    }
    return 0
  })

  if (!isOpen) return null

  const handleCategoryChange = (catId) => {
    const matched = CATEGORIES.find((c) => c.id === catId)
    const newSlot = matched ? matched.slot : 'top'
    setForm((prev) => ({
      ...prev,
      category: catId,
      slot: newSlot,
      accessory_type: newSlot === 'accessory' ? (prev.accessory_type || 'watch') : prev.accessory_type,
    }))
  }

  const handlePhotoUpload = async (file) => {
    if (!file) return
    setUploadError(null)

    // Pre-validation: size check (8 MB)
    if (file.size > 8 * 1024 * 1024) {
      setUploadError('Photograph exceeds the 8 MB maximum size. Please select a smaller photo.')
      return
    }

    // Pre-validation: MIME type check
    const validTypes = ['image/jpeg', 'image/png', 'image/webp', 'image/jpg']
    if (!validTypes.includes(file.type.toLowerCase())) {
      setUploadError('Unsupported file format. Please upload a JPEG, PNG, or WebP photo.')
      return
    }

    setIsProcessingPhoto(true)

    try {
      const res = await api.uploadWardrobePhoto(file)
      setPhotoData(res)

      const st = res.suggested_tags || {}
      const threshold = res.tagging_metadata?.confidence_threshold ?? 0.45
      const lowConfMap = {}

      const readTag = (field) => {
        const entry = st[field]
        if (entry && typeof entry === 'object') {
          return {
            value: entry.value ?? null,
            confidence: typeof entry.confidence === 'number' ? entry.confidence : null,
          }
        }
        return { value: null, confidence: null }
      }

      // Identify low-confidence fields (< threshold or null)
      const checkFields = ['category', 'color', 'pattern', 'silhouette', 'neckline', 'length']
      checkFields.forEach((field) => {
        const { value, confidence } = readTag(field)
        if (value === null || value === undefined || confidence === null || confidence < threshold) {
          lowConfMap[field] = true
        }
      })
      setLowConfidenceFields(lowConfMap)

      const categoryTag = readTag('category').value
      const slotTag = readTag('slot').value
      const colorTag = readTag('color').value
      const secondaryColorTag = readTag('secondary_color').value
      const patternTag = readTag('pattern').value
      const silhouetteTag = readTag('silhouette').value
      const necklineTag = readTag('neckline').value
      const lengthTag = readTag('length').value

      // Pre-fill form values with suggestions where valid
      setForm((prev) => {
        const updated = { ...prev }
        if (categoryTag) {
          updated.category = categoryTag
          const matched = CATEGORIES.find((c) => c.id === categoryTag)
          if (matched) {
            updated.slot = matched.slot
          } else if (slotTag) {
            updated.slot = slotTag
          }
        } else if (slotTag) {
          updated.slot = slotTag
        }
        if (colorTag) {
          updated.primary_color = colorTag
        }
        if (secondaryColorTag) {
          updated.secondary_color = secondaryColorTag
        }
        if (patternTag) {
          updated.pattern = patternTag
        }
        if (silhouetteTag) {
          updated.silhouette = silhouetteTag
        }
        if (necklineTag) {
          updated.neckline = necklineTag
        }
        if (lengthTag) {
          updated.length = lengthTag
        }
        // Auto-fill an editorial title if empty
        if (!updated.name || updated.name.trim() === '') {
          const catLabel = CATEGORIES.find((c) => c.id === updated.category)?.label || updated.category
          const colorCap = updated.primary_color.charAt(0).toUpperCase() + updated.primary_color.slice(1)
          updated.name = `${colorCap} ${catLabel}`
        }
        return updated
      })

      addToast('Garment photograph processed & auto-tagged. Please review suggestions.', 'success')
    } catch (err) {
      setUploadError(err.message || 'Unable to process garment photograph. Please enter details manually.')
    } finally {
      setIsProcessingPhoto(false)
    }
  }

  const handleDrop = (e) => {
    e.preventDefault()
    setIsDragging(false)
    if (e.dataTransfer?.files && e.dataTransfer.files[0]) {
      handlePhotoUpload(e.dataTransfer.files[0])
    }
  }

  const handleDragOver = (e) => {
    e.preventDefault()
    setIsDragging(true)
  }

  const handleDragLeave = (e) => {
    e.preventDefault()
    setIsDragging(false)
  }

  const handleSubmit = async (e) => {
    e.preventDefault()
    setIsSubmitting(true)
    setErrorMsg(null)

    try {
      const confirmedTags = {
        category: form.category,
        slot: form.slot,
        color: form.primary_color.trim().toLowerCase(),
        secondary_color: form.secondary_color ? form.secondary_color.trim().toLowerCase() : null,
        pattern: form.pattern,
        silhouette: form.silhouette || null,
        neckline: form.neckline || null,
        length: form.length || null,
      }

      const payload = {
        name: form.name.trim(),
        category: form.category,
        slot: form.slot,
        color: form.primary_color.trim().toLowerCase(),
        primary_color: form.primary_color.trim().toLowerCase(),
        secondary_color: form.secondary_color ? form.secondary_color.trim().toLowerCase() : null,
        formality: Number(form.formality),
        fit: form.fit,
        pattern: form.pattern,
        silhouette: form.silhouette || null,
        neckline: form.neckline || null,
        length: form.length || null,
        accessory_type: form.slot === 'accessory' || form.accessory_type ? (form.accessory_type || 'other') : null,
        image_path: photoData?.image_path || initialItem?.image_path || null,
        image_thumb_path: photoData?.image_thumb_path || initialItem?.image_thumb_path || null,
        suggested_tags: photoData?.suggested_tags || initialItem?.suggested_tags || null,
        confirmed_tags: confirmedTags,
        tagging_metadata: photoData?.tagging_metadata || initialItem?.tagging_metadata || null,
      }

      if (isEditing) {
        await api.updateWardrobeItem(initialItem.id, payload)
        addToast(`Updated "${form.name}" in your collection.`, 'success')
      } else {
        await api.createWardrobeItem(payload)
        addToast(`Added "${form.name}" to your digital wardrobe.`, 'success')
      }
      if (onItemSaved) onItemSaved()
      onClose()
    } catch (err) {
      setErrorMsg(err.message || 'Error saving wardrobe item.')
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <div className="modal-backdrop animate-fade-in-up" role="dialog" aria-modal="true" aria-labelledby="wardrobe-modal-title">
      <div className="modal-container editorial-modal" style={{ maxWidth: '920px' }}>
        <div className="modal-header">
          <div>
            <span className="eyebrow">Digital Atelier &bull; Archival Acquisition</span>
            <h2 id="wardrobe-modal-title" className="modal-title">
              {isEditing ? 'Refine Garment' : 'Acquire Garment to Wardrobe'}
            </h2>
          </div>
          <button type="button" onClick={onClose} className="modal-close-btn" aria-label="Close modal">
            <X size={20} />
          </button>
        </div>

        {errorMsg && <div className="error-callout" role="alert">{errorMsg}</div>}
        {uploadError && <div className="error-callout" role="alert">{uploadError}</div>}

        <div className="garment-modal-layout">
          {/* Visual Canvas Column: Photo Cutout or Architectural SVG */}
          <div className="garment-preview-column">
            <span className="eyebrow" style={{ textAlign: 'center', display: 'block' }}>
              {photoData?.image_url ? 'Garment Visual' : 'Architectural Draft'}
            </span>

            {/* Skeleton Loading State */}
            {isProcessingPhoto ? (
              <div className="garment-preview-box skeleton-processing-box">
                <div className="skeleton-image skeleton-shimmer" style={{ width: '160px', height: '190px', borderRadius: '6px' }} />
                <div className="processing-indicator">
                  <RefreshCw size={15} className="spin-icon" />
                  <span>Isolating garment & tagging attributes...</span>
                </div>
              </div>
            ) : photoData?.image_url ? (
              /* Real Cutout Photograph */
              <div className="garment-preview-box cutout-preview-container">
                <img
                  src={photoData.image_url}
                  alt={form.name || 'Garment photograph'}
                  className="garment-cutout-img animate-fade-in-up"
                />
                <div className="cutout-preview-actions">
                  <button
                    type="button"
                    onClick={() => fileInputRef.current?.click()}
                    className="btn-editorial-ghost"
                    style={{ fontSize: '0.75rem', padding: '4px 10px' }}
                  >
                    Change Photo
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setPhotoData({
                        image_path: null,
                        image_thumb_path: null,
                        image_url: null,
                        thumb_url: null,
                        suggested_tags: null,
                        tagging_metadata: null,
                      })
                      setLowConfidenceFields({})
                    }}
                    className="btn-editorial-ghost"
                    style={{ fontSize: '0.75rem', padding: '4px 10px', color: 'var(--accent-wine, #7d2020)' }}
                  >
                    Remove Photo
                  </button>
                </div>
              </div>
            ) : (
              /* Offline Architectural SVG Draft */
              <div className="garment-preview-box">
                <GarmentSvg
                  category={form.category}
                  slot={form.slot}
                  primaryColor={form.primary_color}
                  silhouette={form.silhouette}
                  size={170}
                />
              </div>
            )}

            {/* Photo Dropzone & Privacy Wording */}
            <div
              className={`photo-dropzone ${isDragging ? 'is-dragging' : ''}`}
              onDrop={handleDrop}
              onDragOver={handleDragOver}
              onDragLeave={handleDragLeave}
              onClick={() => fileInputRef.current?.click()}
              role="button"
              tabIndex={0}
              onKeyDown={(e) => {
                if (e.key === 'Enter' || e.key === ' ') {
                  fileInputRef.current?.click()
                }
              }}
              aria-label="Upload garment photo"
            >
              <input
                ref={fileInputRef}
                type="file"
                accept="image/jpeg,image/png,image/webp"
                style={{ display: 'none' }}
                onChange={(e) => {
                  if (e.target.files?.[0]) {
                    handlePhotoUpload(e.target.files[0])
                  }
                }}
              />
              <UploadCloud size={20} className="dropzone-icon" />
              <div className="dropzone-text">
                <strong style={{ fontSize: '0.82rem', display: 'block' }}>
                  {photoData?.image_url ? 'Replace photograph' : 'Upload garment photo'}
                </strong>
                <span style={{ fontSize: '0.72rem', color: 'var(--text-secondary)' }}>
                  Drag & drop or browse (JPEG, PNG, WebP up to 8 MB)
                </span>
              </div>
            </div>

            {/* Strict Privacy Guarantee */}
            <div className="photo-privacy-guarantee">
              <Lock size={12} style={{ flexShrink: 0, marginTop: '2px', opacity: 0.7 }} />
              <p>
                Photos are private, encrypted, used solely to auto-tag clothes, and deletable anytime.
              </p>
            </div>

            <div className="preview-caption">
              <strong>{form.name || 'Untitled Garment'}</strong>
              <span>
                {form.primary_color} {form.secondary_color ? `+ ${form.secondary_color}` : ''} &bull; {form.silhouette} &bull; Formality {form.formality}/5
              </span>
            </div>
          </div>

          {/* Garment Form Fields Column (Confirm Step) */}
          <form onSubmit={handleSubmit} className="garment-form-column">
            {photoData?.suggested_tags && (
              <div className="review-callout animate-fade-in-up">
                <Sparkles size={14} style={{ color: 'var(--accent-olive)' }} />
                <span>
                  <strong>Veyra AI Analysis Complete.</strong> Review and adjust suggested tags before saving to your archive.
                </span>
              </div>
            )}

            <div className="form-field">
              <label htmlFor="garment-name" className="input-label">Garment Title</label>
              <input
                id="garment-name"
                type="text"
                className="editorial-input"
                placeholder="e.g. Crisp Oxford Poplin Shirt"
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
                required
              />
            </div>

            {/* Garment Classification with Low-Confidence Badge */}
            <div className="form-field">
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.4rem' }}>
                <span className="input-label" style={{ marginBottom: 0 }}>
                  Garment Classification
                  {lowConfidenceFields.category && (
                    <span className="low-confidence-badge">Not sure — please choose</span>
                  )}
                </span>
                {stylingLane && (
                  <span className="eyebrow" style={{ fontSize: '0.68rem', color: 'var(--accent-olive)' }}>
                    All garments available
                  </span>
                )}
              </div>
              <div className="chip-group">
                {displayedCategories.map((cat) => {
                  const isSuggested = suggestedCategoryIds.includes(cat.id)
                  return (
                    <button
                      key={cat.id}
                      type="button"
                      className={`chip-editorial ${form.category === cat.id ? 'active' : ''}`}
                      onClick={() => handleCategoryChange(cat.id)}
                      title={isSuggested ? 'Suggested for your styling lane' : ''}
                    >
                      {cat.label}
                      {isSuggested && (stylingLane === 'menswear' || stylingLane === 'womenswear') && (
                        <span style={{ fontSize: '0.68rem', opacity: 0.75, marginLeft: '4px' }}>★</span>
                      )}
                    </button>
                  )
                })}
              </div>
            </div>

            {/* Primary & Secondary Color Swatches */}
            <div className="form-field">
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <label htmlFor="primary-color-input" className="input-label">
                  Primary Color
                  {lowConfidenceFields.color && (
                    <span className="low-confidence-badge">Not sure — please choose</span>
                  )}
                </label>
              </div>
              <div className="swatches-container">
                {QUICK_COLORS.map((c) => (
                  <button
                    key={c}
                    type="button"
                    onClick={() => setForm({ ...form, primary_color: c })}
                    className={`color-swatch-chip ${form.primary_color === c ? 'is-selected' : ''}`}
                    title={c}
                  >
                    <span className="swatch-disc" style={{ backgroundColor: c === 'white' ? '#FFFFFF' : c }} />
                    <span className="swatch-name">{c}</span>
                  </button>
                ))}
              </div>
              <input
                id="primary-color-input"
                type="text"
                className="editorial-input"
                placeholder="Or custom color / hex code..."
                value={form.primary_color}
                onChange={(e) => setForm({ ...form, primary_color: e.target.value })}
                style={{ marginTop: '8px' }}
              />
            </div>

            {/* Pattern & Secondary Color */}
            <div className="form-row-2">
              <div className="form-field">
                <label htmlFor="pattern-select" className="input-label">
                  Pattern
                  {lowConfidenceFields.pattern && (
                    <span className="low-confidence-badge">Not sure — please choose</span>
                  )}
                </label>
                <select
                  id="pattern-select"
                  className="editorial-select"
                  value={form.pattern}
                  onChange={(e) => setForm({ ...form, pattern: e.target.value })}
                >
                  {PATTERNS.map((p) => (
                    <option key={p.id} value={p.id}>{p.label}</option>
                  ))}
                </select>
              </div>

              <div className="form-field">
                <label htmlFor="secondary-color-input" className="input-label">
                  Secondary Color (Optional)
                </label>
                <input
                  id="secondary-color-input"
                  type="text"
                  className="editorial-input"
                  placeholder="e.g. cream, charcoal, white"
                  value={form.secondary_color}
                  onChange={(e) => setForm({ ...form, secondary_color: e.target.value })}
                />
              </div>
            </div>

            {/* Formality and Silhouette */}
            <div className="form-row-2">
              <div className="form-field">
                <label htmlFor="formality-select" className="input-label">Formality (1–5)</label>
                <select
                  id="formality-select"
                  className="editorial-select"
                  value={form.formality}
                  onChange={(e) => setForm({ ...form, formality: parseInt(e.target.value, 10) })}
                >
                  <option value={1}>1 — Ultra Casual / Lounge</option>
                  <option value={2}>2 — Casual / Weekend</option>
                  <option value={3}>3 — Smart Casual / Office</option>
                  <option value={4}>4 — Sartorial / Evening</option>
                  <option value={5}>5 — Black Tie / Formal</option>
                </select>
              </div>

              <div className="form-field">
                <label htmlFor="silhouette-select" className="input-label">
                  Silhouette
                  {lowConfidenceFields.silhouette && (
                    <span className="low-confidence-badge">Not sure — please choose</span>
                  )}
                </label>
                <select
                  id="silhouette-select"
                  className="editorial-select"
                  value={form.silhouette}
                  onChange={(e) => setForm({ ...form, silhouette: e.target.value })}
                >
                  {SILHOUETTES.map((s) => {
                    const isSuggested = suggestedSilhouettes.includes(s.id)
                    return (
                      <option key={s.id} value={s.id}>
                        {s.label} {isSuggested && (stylingLane === 'menswear' || stylingLane === 'womenswear') ? '(Suggested)' : ''}
                      </option>
                    )
                  })}
                </select>
              </div>
            </div>

            {/* Neckline and Length */}
            <div className="form-row-2">
              <div className="form-field">
                <label htmlFor="neckline-select" className="input-label">
                  Neckline
                  {lowConfidenceFields.neckline && (
                    <span className="low-confidence-badge">Not sure — please choose</span>
                  )}
                </label>
                <select
                  id="neckline-select"
                  className="editorial-select"
                  value={form.neckline}
                  onChange={(e) => setForm({ ...form, neckline: e.target.value })}
                >
                  {NECKLINES.map((n) => (
                    <option key={n.id} value={n.id}>{n.label}</option>
                  ))}
                </select>
              </div>

              <div className="form-field">
                <label htmlFor="length-select" className="input-label">
                  Length
                  {lowConfidenceFields.length && (
                    <span className="low-confidence-badge">Not sure — please choose</span>
                  )}
                </label>
                <select
                  id="length-select"
                  className="editorial-select"
                  value={form.length}
                  onChange={(e) => setForm({ ...form, length: e.target.value })}
                >
                  {LENGTHS.map((l) => (
                    <option key={l.id} value={l.id}>{l.label}</option>
                  ))}
                </select>
              </div>
            </div>

            {/* Accessory Type */}
            <div className="form-field">
              <label htmlFor="accessory-type-select" className="input-label">
                Accessory Type {form.slot === 'accessory' ? '(Required for accessories)' : '(Optional)'}
              </label>
              <select
                id="accessory-type-select"
                className="editorial-select"
                value={form.accessory_type}
                onChange={(e) => setForm({ ...form, accessory_type: e.target.value })}
              >
                <option value="">None / Standard Apparel</option>
                {ACCESSORY_TYPES.map((a) => (
                  <option key={a.id} value={a.id}>{a.label}</option>
                ))}
              </select>
            </div>

            {/* Modal Actions */}
            <div className="modal-actions-footer">
              <button type="submit" disabled={isSubmitting || isProcessingPhoto} className="btn-editorial-primary">
                {isSubmitting ? 'Recording...' : isEditing ? 'Confirm & Update Garment' : 'Confirm & Add to Wardrobe'}
              </button>
              <button type="button" onClick={onClose} className="btn-editorial-ghost">
                Cancel
              </button>
            </div>
          </form>
        </div>
      </div>
    </div>
  )
}
