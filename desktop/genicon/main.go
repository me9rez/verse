// genicon —— 生成 Verse 的应用图标：渲染 256px PNG，再打包成多尺寸 icon.ico。
// 一次性工具：go run ./genicon 产出 desktop/icon.ico（256/48/32/16，PNG 压缩条目）。
package main

import (
	"bytes"
	"encoding/binary"
	"image"
	"image/color"
	gdraw "golang.org/x/image/draw"
	"image/png"
	"os"
)

const size = 256

func main() {
	img := render()
	png256 := encode(img)

	var ico bytes.Buffer
	entries := []int{16, 32, 48, 64, 128, 256}
	binary.Write(&ico, binary.LittleEndian, uint16(0))     // reserved
	binary.Write(&ico, binary.LittleEndian, uint16(1))     // type: icon
	binary.Write(&ico, binary.LittleEndian, uint16(len(entries)))

	var blobs [][]byte
	for _, s := range entries {
		if s >= 128 {
			// 大尺寸用 PNG 压缩条目（Vista+ 支持，省体积）
			var b bytes.Buffer
			if s == size {
				b.Write(png256)
			} else {
				b.Write(encode(scale(img, s)))
			}
			blobs = append(blobs, b.Bytes())
		} else {
			// 小尺寸必须用 32bpp BMP/DIB 条目：GDI（任务栏/资源管理器小图）不认 PNG
			blobs = append(blobs, bmpEntry(scale(img, s)))
		}
	}

	offset := 6 + 16*len(entries)   // header + directory
	for i, s := range entries {
		ico.WriteByte(byte(s % 256))   // width (0 = 256)
		ico.WriteByte(byte(s % 256))   // height
		ico.WriteByte(0)               // palette
		ico.WriteByte(0)               // reserved
		binary.Write(&ico, binary.LittleEndian, uint16(1))   // planes
		binary.Write(&ico, binary.LittleEndian, uint16(32))  // bpp
		binary.Write(&ico, binary.LittleEndian, uint32(len(blobs[i])))
		binary.Write(&ico, binary.LittleEndian, uint32(offset))
		offset += len(blobs[i])
	}
	for _, b := range blobs {
		ico.Write(b)
	}
	if err := os.WriteFile("icon.ico", ico.Bytes(), 0o644); err != nil {
		panic(err)
	}
	// 顺带产 256px PNG（mygo.config 的 icon 字段用它嵌 Windows 资源）
	if err := os.WriteFile("icon.png", png256, 0o644); err != nil {
		panic(err)
	}
}

// bmpEntry —— ICO 的 32bpp BI_RGB DIB 条目：BITMAPINFOHEADER（高度×2，含 AND mask）+
// 自底向上的 BGRA 像素 + 全零 AND mask（透明度走 alpha 通道）。
func bmpEntry(img image.Image) []byte {
	b := img.Bounds()
	w, h := b.Dx(), b.Dy()
	var out bytes.Buffer
	// BITMAPINFOHEADER (40)
	binary.Write(&out, binary.LittleEndian, uint32(40))
	binary.Write(&out, binary.LittleEndian, uint32(w))
	binary.Write(&out, binary.LittleEndian, uint32(h*2))   // XOR+AND
	binary.Write(&out, binary.LittleEndian, uint16(1))
	binary.Write(&out, binary.LittleEndian, uint16(32))
	binary.Write(&out, binary.LittleEndian, uint32(0))     // BI_RGB
	binary.Write(&out, binary.LittleEndian, uint32(w*h*4)) // 图像大小
	binary.Write(&out, binary.LittleEndian, int32(0))      // ppm x
	binary.Write(&out, binary.LittleEndian, int32(0))      // ppm y
	binary.Write(&out, binary.LittleEndian, uint32(0))
	binary.Write(&out, binary.LittleEndian, uint32(0))
	// XOR：自底向上 BGRA
	for y := h - 1; y >= 0; y-- {
		for x := 0; x < w; x++ {
			r, g, bl, a := img.At(b.Min.X+x, b.Min.Y+y).RGBA()
			if a == 0 {
				out.Write([]byte{0, 0, 0, 0})
			} else {
				out.WriteByte(uint8(bl >> 8))
				out.WriteByte(uint8(g >> 8))
				out.WriteByte(uint8(r >> 8))
				out.WriteByte(uint8(a >> 8))
			}
		}
	}
	// AND mask：全零（1bpp，每行 4 字节对齐），透明度已由 alpha 表达
	maskRow := ((w + 31) / 32) * 4
	out.Write(make([]byte, maskRow*h))
	return out.Bytes()
}

// render —— 黑色圆角方块 + 白色 "V"（黑白极简风）；四角真透明
// （mygo 的 exe 图标管线全尺寸 PNG 条目，alpha 正常）。
func render() image.Image {
	img := image.NewNRGBA(image.Rect(0, 0, size, size))
	// 圆角比例 ~31%：256px 下 78px；缩到任务栏 16px 后仍有 ~5px 可见的圆角
	radius := 78
	for y := 0; y < size; y++ {
		for x := 0; x < size; x++ {
			if rounded(x, y, size, radius) {
				img.Set(x, y, colorHex(0x161616))
			} else {
				img.Set(x, y, colorHex(0x00000000))
			}
		}
	}
	// 白色 V：两条粗线段（左上→中下→右上）
	line(img, 62, 58, 128, 200, 30)
	line(img, 128, 200, 194, 58, 30)
	return img
}

func rounded(x, y, size, radius int) bool {
	r := radius
	nx := minInt(x, size-1-x)
	ny := minInt(y, size-1-y)
	if nx >= r || ny >= r {
		return true
	}
	dx, dy := r-nx, r-ny
	return dx*dx+dy*dy <= r*r
}

func line(img *image.NRGBA, x0, y0, x1, y1, width int) {
	steps := 400
	for i := 0; i <= steps; i++ {
		t := float64(i) / float64(steps)
		cx := x0 + int(float64(x1-x0)*t)
		cy := y0 + int(float64(y1-y0)*t)
		half := width / 2
		for dy := -half; dy <= half; dy++ {
			for dx := -half; dx <= half; dx++ {
				px, py := cx+dx, cy+dy
				if px < 0 || py < 0 || px >= size || py >= size {
					continue
				}
				if dx*dx+dy*dy <= half*half {
					img.Set(px, py, colorHex(0xFFFFFF))
				}
			}
		}
	}
}

func scale(src image.Image, s int) image.Image {
	dst := image.NewNRGBA(image.Rect(0, 0, s, s))
	gdraw.CatmullRom.Scale(dst, dst.Rect, src, src.Bounds(), gdraw.Over, nil)
	return dst
}

func encode(img image.Image) []byte {
	var b bytes.Buffer
	if err := png.Encode(&b, img); err != nil {
		panic(err)
	}
	return b.Bytes()
}

func colorHex(c uint32) color.RGBA {
	return color.RGBA{R: uint8(c >> 16), G: uint8(c >> 8), B: uint8(c), A: 0xFF}
}

func minInt(a, b int) int {
	if a < b {
		return a
	}
	return b
}
