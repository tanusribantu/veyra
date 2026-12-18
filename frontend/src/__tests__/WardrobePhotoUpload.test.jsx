import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, fireEvent, waitFor, act } from '@testing-library/react'
import React from 'react'
import WardrobeItemModal from '../components/WardrobeItemModal'
import GarmentVisual from '../components/GarmentVisual'
import { ToastProvider } from '../components/Toast'
import { api } from '../services/api'

vi.mock('../services/api', () => ({
  api: {
    createWardrobeItem: vi.fn(),
    updateWardrobeItem: vi.fn(),
    uploadWardrobePhoto: vi.fn(),
  },
}))

describe('Phase 4C: Wardrobe Photo Upload, Confirm Step, and Visual Fallback', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('displays photo upload dropzone with strict privacy guarantee wording', () => {
    render(
      <ToastProvider>
        <WardrobeItemModal isOpen={true} onClose={() => {}} />
      </ToastProvider>
    )

    expect(screen.getByText(/Upload garment photo/i)).toBeInTheDocument()
    expect(
      screen.getByText(/Photos are private, encrypted, used solely to auto-tag clothes, and deletable anytime/i)
    ).toBeInTheDocument()
  })

  it('executes photo upload flow using nested {value, confidence} shape and pre-fills form with cutout preview', async () => {
    const mockUploadResponse = {
      image_path: 'usr_1/abc12345.webp',
      image_thumb_path: 'usr_1/abc12345_thumb.webp',
      image_url: 'https://example.com/cutout.webp',
      thumb_url: 'https://example.com/cutout_thumb.webp',
      suggested_tags: {
        category: { value: 'jacket', confidence: 0.91, raw_prediction: 'jacket' },
        slot: { value: 'top', confidence: 0.91 },
        color: { value: 'navy', confidence: 0.95, raw_prediction: 'navy' },
        secondary_color: { value: 'cream', confidence: 0.72 },
        pattern: { value: 'solid', confidence: 0.88, raw_prediction: 'solid' },
        silhouette: { value: 'fitted', confidence: 0.82, raw_prediction: 'fitted' },
        neckline: { value: null, confidence: 0.28, raw_prediction: 'collared' },
        length: { value: 'regular', confidence: 0.79, raw_prediction: 'regular' },
      },
      tagging_metadata: {
        ml_available: true,
        colors_only: false,
        model_name: 'open_clip/ViT-B-32',
        confidence_threshold: 0.45,
        background_removed: false,
      },
    }

    let resolveUpload
    api.uploadWardrobePhoto.mockReturnValue(
      new Promise((resolve) => {
        resolveUpload = resolve
      })
    )

    render(
      <ToastProvider>
        <WardrobeItemModal isOpen={true} onClose={() => {}} />
      </ToastProvider>
    )

    const file = new File(['fake-image-bytes'], 'garment.jpg', { type: 'image/jpeg' })
    const dropzone = screen.getByRole('button', { name: /Upload garment photo/i })
    const fileInput = dropzone.querySelector('input[type="file"]')

    await act(async () => {
      fireEvent.change(fileInput, { target: { files: [file] } })
    })

    // Skeleton indicator is visible while uploading
    expect(screen.getByText(/Isolating garment & tagging attributes/i)).toBeInTheDocument()

    // Resolve upload API call
    await act(async () => {
      resolveUpload(mockUploadResponse)
    })

    // Pre-filled title, colors, silhouette, and cutout photo
    await waitFor(() => {
      expect(screen.getByDisplayValue(/Navy Jacket \/ Blazer/i)).toBeInTheDocument()
    })

    expect(screen.getByLabelText(/Primary Color/i)).toHaveValue('navy')
    expect(screen.getByLabelText(/Secondary Color/i)).toHaveValue('cream')
    expect(screen.getByLabelText(/Silhouette/i)).toHaveValue('fitted')
    expect(screen.getByLabelText(/Pattern/i)).toHaveValue('solid')

    const cutoutImg = screen.getByRole('img', { name: /Navy Jacket \/ Blazer/i })
    expect(cutoutImg).toHaveAttribute('src', 'https://example.com/cutout.webp')

    // Only neckline was below threshold
    const lowConfBadges = screen.getAllByText(/Not sure — please choose/i)
    expect(lowConfBadges).toHaveLength(1)
  })

  it('displays "Not sure — please choose" badge only for low-confidence or null attribute fields', async () => {
    const mockUploadResponse = {
      image_path: 'usr_1/abc.webp',
      image_thumb_path: 'usr_1/abc_thumb.webp',
      image_url: 'https://example.com/cutout.webp',
      thumb_url: 'https://example.com/cutout_thumb.webp',
      suggested_tags: {
        category: { value: 'shirt', confidence: 0.85, raw_prediction: 'shirt' },
        slot: { value: 'top', confidence: 0.85 },
        color: { value: 'white', confidence: 0.90, raw_prediction: 'white' },
        secondary_color: { value: null, confidence: 0.0 },
        pattern: { value: 'striped', confidence: 0.88, raw_prediction: 'striped' },
        silhouette: { value: 'straight', confidence: 0.80, raw_prediction: 'straight' },
        neckline: { value: null, confidence: 0.25, raw_prediction: 'scoop' },
        length: { value: 'regular', confidence: 0.75, raw_prediction: 'regular' },
      },
      tagging_metadata: {
        ml_available: true,
        colors_only: false,
        model_name: 'open_clip/ViT-B-32',
        confidence_threshold: 0.45,
        background_removed: false,
      },
    }

    api.uploadWardrobePhoto.mockResolvedValue(mockUploadResponse)

    render(
      <ToastProvider>
        <WardrobeItemModal isOpen={true} onClose={() => {}} />
      </ToastProvider>
    )

    const file = new File(['data'], 'shirt.png', { type: 'image/png' })
    const dropzone = screen.getByRole('button', { name: /Upload garment photo/i })
    const fileInput = dropzone.querySelector('input[type="file"]')

    await act(async () => {
      fireEvent.change(fileInput, { target: { files: [file] } })
    })

    await waitFor(() => {
      const lowConfBadges = screen.getAllByText(/Not sure — please choose/i)
      expect(lowConfBadges).toHaveLength(1)
    })

    expect(screen.getByLabelText(/Neckline/i).closest('.form-field')).toHaveTextContent(/Not sure — please choose/i)
    expect(screen.getByLabelText(/Primary Color/i).closest('.form-field')).not.toHaveTextContent(/Not sure — please choose/i)
  })

  it('never auto-saves tags, preserves nested suggested_tags, and saves confirmed_tags with color key on submit', async () => {
    const mockUploadResponse = {
      image_path: 'usr_1/img.webp',
      image_thumb_path: 'usr_1/img_thumb.webp',
      image_url: 'https://example.com/img.webp',
      thumb_url: 'https://example.com/img_thumb.webp',
      suggested_tags: {
        category: { value: 'shirt', confidence: 0.85, raw_prediction: 'shirt' },
        slot: { value: 'top', confidence: 0.85 },
        color: { value: 'blue', confidence: 0.90, raw_prediction: 'blue' },
        secondary_color: { value: null, confidence: 0.0 },
        pattern: { value: 'solid', confidence: 0.80, raw_prediction: 'solid' },
        silhouette: { value: 'straight', confidence: 0.75, raw_prediction: 'straight' },
        neckline: { value: 'collared', confidence: 0.80, raw_prediction: 'collared' },
        length: { value: 'regular', confidence: 0.75, raw_prediction: 'regular' },
      },
      tagging_metadata: {
        ml_available: true,
        colors_only: false,
        model_name: 'open_clip/ViT-B-32',
        confidence_threshold: 0.45,
        background_removed: false,
      },
    }

    api.uploadWardrobePhoto.mockResolvedValue(mockUploadResponse)
    api.createWardrobeItem.mockResolvedValue({ id: 'new_item_1' })

    const handleSaved = vi.fn()
    const handleClose = vi.fn()

    render(
      <ToastProvider>
        <WardrobeItemModal isOpen={true} onClose={handleClose} onItemSaved={handleSaved} />
      </ToastProvider>
    )

    const file = new File(['data'], 'shirt.jpg', { type: 'image/jpeg' })
    const dropzone = screen.getByRole('button', { name: /Upload garment photo/i })
    const fileInput = dropzone.querySelector('input[type="file"]')

    await act(async () => {
      fireEvent.change(fileInput, { target: { files: [file] } })
    })

    await waitFor(() => {
      expect(screen.getByLabelText(/Garment Title/i)).toHaveValue('Blue Tailored Shirt')
    })

    // Assert createWardrobeItem was NOT called yet (never auto-saves)
    expect(api.createWardrobeItem).not.toHaveBeenCalled()

    // User modifies silhouette from 'straight' to 'relaxed'
    fireEvent.change(screen.getByLabelText(/Silhouette/i), { target: { value: 'relaxed' } })

    // User clicks submit
    const submitBtn = screen.getByRole('button', { name: /Confirm & Add to Wardrobe/i })
    await act(async () => {
      fireEvent.click(submitBtn)
    })

    expect(api.createWardrobeItem).toHaveBeenCalledTimes(1)
    expect(api.createWardrobeItem).toHaveBeenCalledWith(
      expect.objectContaining({
        image_path: 'usr_1/img.webp',
        image_thumb_path: 'usr_1/img_thumb.webp',
        color: 'blue',
        suggested_tags: expect.objectContaining({
          category: expect.objectContaining({ value: 'shirt', confidence: 0.85 }),
          color: expect.objectContaining({ value: 'blue', confidence: 0.90 }),
          silhouette: expect.objectContaining({ value: 'straight', confidence: 0.75 }),
        }),
        confirmed_tags: expect.objectContaining({
          category: 'shirt',
          slot: 'top',
          color: 'blue',
          silhouette: 'relaxed',
        }),
      })
    )
    expect(handleSaved).toHaveBeenCalled()
    expect(handleClose).toHaveBeenCalled()
  })

  it('shows friendly client-side validation errors for oversize files and unsupported formats', async () => {
    render(
      <ToastProvider>
        <WardrobeItemModal isOpen={true} onClose={() => {}} />
      </ToastProvider>
    )

    const dropzone = screen.getByRole('button', { name: /Upload garment photo/i })
    const fileInput = dropzone.querySelector('input[type="file"]')

    // 1. Oversize file (> 8 MB)
    const largeFile = new File([''], 'huge.jpg', { type: 'image/jpeg' })
    Object.defineProperty(largeFile, 'size', { value: 9 * 1024 * 1024 })

    await act(async () => {
      fireEvent.change(fileInput, { target: { files: [largeFile] } })
    })

    expect(
      screen.getByText(/Photograph exceeds the 8 MB maximum size/i)
    ).toBeInTheDocument()

    // 2. Unsupported format (.txt or .pdf)
    const invalidFile = new File(['sample'], 'doc.pdf', { type: 'application/pdf' })
    await act(async () => {
      fireEvent.change(fileInput, { target: { files: [invalidFile] } })
    })

    expect(
      screen.getByText(/Unsupported file format/i)
    ).toBeInTheDocument()
  })

  describe('GarmentVisual Component Fallback', () => {
    it('renders real photo <img> when imageUrl is provided', () => {
      render(
        <GarmentVisual
          imageUrl="https://example.com/linen-shirt.webp"
          alt="Ivory Linen Shirt"
          category="shirt"
          slot="top"
          primaryColor="cream"
        />
      )

      const img = screen.getByRole('img', { name: /Ivory Linen Shirt/i })
      expect(img).toBeInTheDocument()
      expect(img.tagName.toLowerCase()).toBe('img')
      expect(img).toHaveAttribute('src', 'https://example.com/linen-shirt.webp')
    })

    it('prefers item.thumb_url over item.image_url when rendering from an item object', () => {
      render(
        <GarmentVisual
          item={{
            name: 'Navy Overshirt',
            category: 'shirt',
            slot: 'top',
            color: 'navy',
            thumb_url: 'https://example.com/overshirt_thumb.webp',
            image_url: 'https://example.com/overshirt_full.webp',
          }}
        />
      )

      const img = screen.getByRole('img', { name: /Navy Overshirt/i })
      expect(img.tagName.toLowerCase()).toBe('img')
      expect(img).toHaveAttribute('src', 'https://example.com/overshirt_thumb.webp')
    })

    it('falls back to architectural GarmentSvg when imageUrl is missing', () => {
      render(
        <GarmentVisual
          imageUrl={null}
          alt="Ivory Linen Shirt"
          category="shirt"
          slot="top"
          primaryColor="cream"
        />
      )

      const svg = screen.getByRole('img', { name: /Ivory Linen Shirt/i })
      expect(svg.tagName.toLowerCase()).toBe('svg')
    })

    it('falls back to architectural GarmentSvg when <img> encounters load error', () => {
      render(
        <GarmentVisual
          imageUrl="https://example.com/broken-link.webp"
          alt="Silk Blouse"
          category="blouse"
          slot="top"
          primaryColor="burgundy"
        />
      )

      const img = screen.getByRole('img', { name: /Silk Blouse/i })
      expect(img.tagName.toLowerCase()).toBe('img')

      fireEvent.error(img)

      const svg = screen.getByRole('img', { name: /Silk Blouse/i })
      expect(svg.tagName.toLowerCase()).toBe('svg')
    })
  })
})
