import Foundation
import CoreGraphics

// Original vector controls. The app renders these as tinted alpha masks.
let dir=URL(fileURLWithPath:"build/icons",isDirectory:true)
try FileManager.default.createDirectory(at:dir,withIntermediateDirectories:true)
let n=96
let white=CGColor(gray:1,alpha:1)
func icon(_ name:String,_ block:(CGContext)->Void){
    var a=[UInt8](repeating:0,count:n*n)
    a.withUnsafeMutableBytes { raw in
        let c=CGContext(data:raw.baseAddress,width:n,height:n,bitsPerComponent:8,bytesPerRow:n,space:CGColorSpaceCreateDeviceGray(),bitmapInfo:CGImageAlphaInfo.none.rawValue)!
        c.setFillColor(white);c.setStrokeColor(white);c.setLineWidth(1.95);c.setLineJoin(.round);c.setLineCap(.round)
        c.translateBy(x:0,y:CGFloat(n));c.scaleBy(x:4,y:-4)
        block(c)
    }
    try! Data(a).write(to:dir.appendingPathComponent(name+".mask"))
}
extension CGContext {
    func shape(_ data:[CGFloat],fill:Bool=false,close:Bool=false){
        beginPath();move(to:CGPoint(x:data[0],y:data[1]))
        for i in stride(from:2,to:data.count,by:2){addLine(to:CGPoint(x:data[i],y:data[i+1]))}
        if close{closePath()}
        if fill {fillPath()} else {strokePath()}
    }
    func box(_ x:CGFloat,_ y:CGFloat,_ w:CGFloat,_ h:CGFloat,_ r:CGFloat,_ solid:Bool=false){
        addPath(CGPath(roundedRect:CGRect(x:x,y:y,width:w,height:h),cornerWidth:r,cornerHeight:r,transform:nil))
        if solid{fillPath()}else{strokePath()}
    }
    func dot(_ x:CGFloat,_ y:CGFloat,_ r:CGFloat,_ solid:Bool=false){
        let s=CGRect(x:x-r,y:y-r,width:r*2,height:r*2)
        if solid{fillEllipse(in:s)}else{strokeEllipse(in:s)}
    }
}
icon("close"){$0.shape([6,6,18,18]);$0.shape([18,6,6,18])}
icon("minus"){$0.shape([5,12,19,12])}
icon("plus"){$0.shape([5,12,19,12]);$0.shape([12,5,12,19])}
icon("back"){$0.shape([15.5,5,8.5,12,15.5,19])}
icon("next"){$0.shape([8.5,5,15.5,12,8.5,19])}
icon("down"){$0.shape([5,9,12,16,19,9])}
icon("first"){$0.shape([18,5,11,12,18,19]);$0.shape([6,5,6,19])}
icon("last"){$0.shape([6,5,13,12,6,19]);$0.shape([18,5,18,19])}
icon("check"){$0.setLineWidth(2.5);$0.shape([4,12,9.5,17.5,20,6.5])}
icon("search"){$0.dot(10.3,10.3,7.1);$0.shape([15.7,15.7,21,21])}
icon("info"){$0.dot(12,12,9.2);$0.dot(12,7.6,1.15,true);$0.shape([12,11,12,16.3])}
icon("phone"){$0.box(5.5,2,13,20,3);$0.shape([10.5,18.5,13.5,18.5])}
icon("usb"){$0.shape([8,3,8,7]);$0.shape([16,3,16,7]);$0.shape([4,7,20,7]);$0.shape([6,7,6,13,10,17,14,17,18,13,18,7]);$0.shape([12,17,12,22])}
icon("linked"){$0.box(3,2,12,20,3);$0.shape([7,18.5,10,18.5]);$0.setLineWidth(2.5);$0.shape([10,11,14,15,22,6])}
icon("list"){$0.shape([5,7,20,7]);$0.shape([5,12,20,12]);$0.shape([5,17,20,17])}
icon("settings"){c in for i in 0..<3 {let y:CGFloat=CGFloat(5+i*7);let x:CGFloat=i==1 ? 8:16;c.shape([3,y,x-2.6,y]);c.dot(x,y,2.4);c.shape([x+2.6,y,21,y])}}
icon("trash"){$0.shape([3,6,21,6]);$0.shape([6,6,7,21,17,21,18,6]);$0.shape([9,6,9,3,15,3,15,6]);$0.shape([10,10,10.5,16]);$0.shape([14,10,13.5,16])}
icon("saved"){$0.shape([4,5,6,3,16,3,21,8,21,19,19,21,5,21,3,19,3,5],close:true);$0.shape([8,21,8,13,16,13,16,21]);$0.shape([8,3,8,8,15,8,15,3])}
icon("clock"){$0.dot(12,12,9.3);$0.shape([12,6,12,12,16,14])}
icon("person"){$0.dot(12,7.5,4);$0.move(to:.init(x:4,y:21));$0.addCurve(to:.init(x:20,y:21),control1:.init(x:4,y:12),control2:.init(x:20,y:12));$0.strokePath()}
icon("group"){$0.dot(9,8,3.8);$0.move(to:.init(x:2,y:20));$0.addCurve(to:.init(x:16,y:20),control1:.init(x:2,y:12),control2:.init(x:16,y:12));$0.strokePath();$0.move(to:.init(x:16,y:4));$0.addCurve(to:.init(x:16,y:11),control1:.init(x:21,y:4),control2:.init(x:21,y:11));$0.strokePath();$0.move(to:.init(x:18,y:14.5));$0.addQuadCurve(to:.init(x:22,y:20),control:.init(x:22,y:15));$0.strokePath()}
icon("trap"){$0.shape([3,9,7,4,17,4,21,9,12,21],close:true);$0.shape([3,9,21,9]);$0.shape([12,4,8.5,9,12,21,15.5,9,12,4])}
icon("item"){$0.shape([3,7,12,2,21,7,21,17,12,22,3,17],close:true);$0.shape([3,7,12,12,21,7]);$0.shape([12,12,12,22]);$0.shape([7.5,4.5,16.5,9.5])}
icon("car"){$0.box(2,10,20,8,2);$0.shape([4,10,7,5,17,5,20,10]);$0.shape([5,18,5,20]);$0.shape([19,18,19,20]);$0.shape([6,14,7,14]);$0.shape([17,14,18,14])}
icon("grid"){c in for x in [3.0,13.5]{for y in [3.0,13.5]{c.box(x,y,7.5,7.5,2)}}}
icon("qr"){$0.box(3,3,7,7,1);$0.box(14,3,7,7,1);$0.box(3,14,7,7,1);$0.shape([14,14,17,14,17,17,21,17,21,21]);$0.shape([14,18.5,14,21,17,21]);$0.dot(21,14,1,true)}
icon("erase"){$0.shape([2,12,8,4,21,4,21,20,8,20],close:true);$0.shape([10,9,16,15]);$0.shape([16,9,10,15])}
icon("power"){$0.shape([12,2,12,11]);$0.addArc(center:.init(x:12,y:12.8),radius:8.7,startAngle:-1,endAngle:CGFloat.pi+1,clockwise:false);$0.strokePath()}
icon("swap"){$0.shape([3,8,20,8,15.5,3.5]);$0.shape([21,16,4,16,8.5,20.5])}
icon("filter"){$0.shape([3,5,21,5,14,13,14,20,10,18,10,13],close:true)}
for filled in [false,true] {
 icon(filled ? "star-full":"star"){ c in
    var a=[CGFloat]()
    for i in 0..<10 {let r=CGFloat(i%2==0 ? 10.1:5.25),t=CGFloat(i)*CGFloat.pi/5-CGFloat.pi/2;a += [12+cos(t)*r,12.4+sin(t)*r]}
    c.setLineWidth(1.8);c.shape(a,fill:filled,close:true)
 }
}
icon("right"){$0.shape([3,12,21,12]);$0.shape([14,5,21,12,14,19])}
icon("verified"){$0.dot(12,12,10,true);$0.setStrokeColor(CGColor(gray:0,alpha:1));$0.shape([7,12,10.5,15.5,17,8.5])}
icon("target"){$0.dot(12,12,9);$0.dot(12,12,4,true)}
icon("empty"){$0.dot(12,12,9)}
icon("save"){$0.shape([4,15,4,21,20,21,20,15]);$0.shape([12,2,12,15]);$0.shape([7,10,12,15,17,10])}
icon("adventure"){$0.shape([3,5,10,3,15,5,21,3,21,19,15,21,10,19,3,21],close:true);$0.shape([10,3,10,19]);$0.shape([15,5,15,21])}
icon("warn"){$0.shape([12,3,22,21,2,21],close:true);$0.shape([12,10,12,14]);$0.dot(12,17.5,1.2,true)}
