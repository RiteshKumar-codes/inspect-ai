
import express from 'express'
import path from 'path'

import upload from '../middleware/uploadMiddleware.js'
import { authenticateUser } from '../middleware/authMiddleware.js'

const router = express.Router()

router.post(
  '/image',
  authenticateUser,
  upload.single('image'),
  (req, res) => {
    if (!req.file) {
      return res.status(400).json({
        success: false,
        message: 'Please upload an image.',
      })
    }

    const imagePath = `/uploads/${req.file.filename}`

    return res.status(201).json({
      success: true,
      message: 'Image uploaded successfully.',
      image: {
        filename: req.file.filename,
        originalName: req.file.originalname,
        mimeType: req.file.mimetype,
        size: req.file.size,
        path: imagePath,
      },
    })
  }
)

export default router
