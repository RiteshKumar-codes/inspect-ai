
import multer from 'multer'
import path from 'path'
import crypto from 'crypto'
import fs from 'fs'

const uploadDirectory = path.resolve('uploads')

// Ensure upload directory exists.
fs.mkdirSync(uploadDirectory, { recursive: true })

// Configure where and how files are stored.
const storage = multer.diskStorage({
  destination: (req, file, cb) => {
    cb(null, uploadDirectory)
  },

  filename: (req, file, cb) => {
    const uniqueName = `${crypto.randomUUID()}${path.extname(file.originalname).toLowerCase()}`
    cb(null, uniqueName)
  },
})

// Initial MIME type and extension checks.
// These checks are useful but are not sufficient
// to prove that a file really contains an image.
const allowedTypes = new Set([
  'image/jpeg',
  'image/png',
  'image/webp',
])

const allowedExtensions = new Set([
  '.jpg',
  '.jpeg',
  '.png',
  '.webp',
])

const fileFilter = (req, file, cb) => {
  const extension = path.extname(file.originalname).toLowerCase()

  if (
    allowedTypes.has(file.mimetype) &&
    allowedExtensions.has(extension)
  ) {
    return cb(null, true)
  }

  cb(new Error('Only JPG, PNG and WEBP images are allowed.'))
}

const upload = multer({
  storage,
  fileFilter,
  limits: {
    fileSize: 5 * 1024 * 1024,
    files: 1,
  },
})

export default upload
