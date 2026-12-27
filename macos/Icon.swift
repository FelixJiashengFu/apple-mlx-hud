import AppKit
let out = URL(fileURLWithPath: CommandLine.arguments[1])
for size in [16,32,128,256,512] {
    for scale in [1,2] {
        let px = size * scale
        let rep = NSBitmapImageRep(bitmapDataPlanes:nil,pixelsWide:px,pixelsHigh:px,bitsPerSample:8,
            samplesPerPixel:4,hasAlpha:true,isPlanar:false,colorSpaceName:.deviceRGB,bytesPerRow:0,bitsPerPixel:0)!
        let ctx=NSGraphicsContext(bitmapImageRep:rep)!
        NSGraphicsContext.saveGraphicsState()
        NSGraphicsContext.current=ctx
        ctx.cgContext.scaleBy(x:CGFloat(px)/1024,y:CGFloat(px)/1024)
        let box=NSBezierPath(roundedRect:NSRect(x:58,y:58,width:908,height:908),xRadius:207,yRadius:207)
        NSGradient(starting:NSColor(srgbRed:0.06,green:0.08,blue:0.11,alpha:1),
                   ending:NSColor(srgbRed:0.13,green:0.21,blue:0.23,alpha:1))!.draw(in:box,angle:90)
        NSColor(white:1,alpha:0.10).setStroke()
        box.lineWidth=7
        box.stroke()
        func polygon(_ color:NSColor, _ pairs:[(CGFloat,CGFloat)]){
            let shape=NSBezierPath()
            for (i,p) in pairs.enumerated(){
                let pt=NSPoint(x:152+p.0*18,y:872-p.1*18)
                if i==0 {shape.move(to:pt)} else {shape.line(to:pt)}
            }
            shape.close()
            color.setFill()
            shape.fill()
        }
        let light=NSColor(srgbRed:0.37,green:0.94,blue:0.74,alpha:1)
        let deep=NSColor(srgbRed:0.09,green:0.57,blue:0.44,alpha:1)
        polygon(light,[(0,33),(13,7),(20,7),(7,33)])
        polygon(deep,[(13,7),(20,7),(29,24),(25,31)])
        polygon(light,[(11,33),(25,7),(32,7),(18,33)])
        polygon(NSColor(srgbRed:0.2,green:0.81,blue:0.63,alpha:1),[(25,7),(32,7),(40,22),(40,33),(39,33)])
        NSGraphicsContext.restoreGraphicsState()
        let suffix = scale==2 ? "@2x" : ""
        try rep.representation(using:.png,properties:[:])!.write(to:out.appendingPathComponent("icon_\(size)x\(size)\(suffix).png"))
    }
}
