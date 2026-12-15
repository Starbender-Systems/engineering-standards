using System.Globalization;
using System.Xml.Linq;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.CSharp.Syntax;

namespace LibraryContracts;

/// <summary>Read the actual compiler output, including generator emissions, using the target's reference closure.</summary>
public static class Surface
{
    private static readonly SymbolDisplayFormat Signature = new(
        globalNamespaceStyle: SymbolDisplayGlobalNamespaceStyle.Omitted,
        typeQualificationStyle: SymbolDisplayTypeQualificationStyle.NameAndContainingTypesAndNamespaces,
        genericsOptions: SymbolDisplayGenericsOptions.IncludeTypeParameters | SymbolDisplayGenericsOptions.IncludeTypeConstraints |
            SymbolDisplayGenericsOptions.IncludeVariance,
        memberOptions: SymbolDisplayMemberOptions.IncludeContainingType | SymbolDisplayMemberOptions.IncludeType |
            SymbolDisplayMemberOptions.IncludeModifiers | SymbolDisplayMemberOptions.IncludeParameters |
            SymbolDisplayMemberOptions.IncludeAccessibility | SymbolDisplayMemberOptions.IncludeRef |
            SymbolDisplayMemberOptions.IncludeExplicitInterface | SymbolDisplayMemberOptions.IncludeConstantValue,
        parameterOptions: SymbolDisplayParameterOptions.IncludeType | SymbolDisplayParameterOptions.IncludeName |
            SymbolDisplayParameterOptions.IncludeDefaultValue | SymbolDisplayParameterOptions.IncludeParamsRefOut |
            SymbolDisplayParameterOptions.IncludeExtensionThis,
        propertyStyle: SymbolDisplayPropertyStyle.ShowReadWriteDescriptor,
        kindOptions: SymbolDisplayKindOptions.IncludeTypeKeyword | SymbolDisplayKindOptions.IncludeMemberKeyword,
        miscellaneousOptions: SymbolDisplayMiscellaneousOptions.UseSpecialTypes |
            SymbolDisplayMiscellaneousOptions.EscapeKeywordIdentifiers | SymbolDisplayMiscellaneousOptions.IncludeNullableReferenceTypeModifier);

    public static object Read(Request request, CancellationToken token)
    {
        var target = MetadataReference.CreateFromFile(request.Assembly);
        var references = request.References.Distinct(StringComparer.Ordinal).Select(p => MetadataReference.CreateFromFile(p)).ToArray();
        var compilation = CSharpCompilation.Create("ConsumerContractInspection", references: references.Append(target),
            options: new CSharpCompilationOptions(OutputKind.DynamicallyLinkedLibrary, metadataImportOptions: MetadataImportOptions.All));
        var assembly = compilation.GetAssemblyOrModuleSymbol(target) as IAssemblySymbol
            ?? throw new InvalidDataException("Unable to load compiled assembly.");
        var docs = request.Xml is null ? new Dictionary<string, XElement>() :
            XDocument.Load(request.Xml).Descendants("member").ToDictionary(x => (string)x.Attribute("name")!);
        var result = new SortedDictionary<string, object>(StringComparer.Ordinal);
        var declarations = new Dictionary<string, SortedSet<string>>(StringComparer.Ordinal);
        var calls = IntegrationCalls(request, references, declarations, token);

        void Visit(ISymbol symbol)
        {
            token.ThrowIfCancellationRequested();
            if (symbol is INamespaceSymbol ns)
            {
                foreach (var member in ns.GetMembers()) Visit(member);
                return;
            }
            if (!Accessible(symbol)) return;
            if (symbol is IMethodSymbol { AssociatedSymbol: not null } or IMethodSymbol { MethodKind: MethodKind.StaticConstructor })
                return;
            if (symbol.Name.Contains('<') || symbol.IsImplicitlyDeclared && symbol is not IMethodSymbol)
                return;
            if (symbol is IFieldSymbol { Name: "value__", ContainingType.TypeKind: TypeKind.Enum }) return;
            var id = symbol.GetDocumentationCommentId();
            if (id is null) return;
            var type = symbol as INamedTypeSymbol;
            var method = symbol as IMethodSymbol;
            CheckResolution(symbol);
            var parents = new List<ISymbol>();
            if (type?.BaseType is not null) parents.Add(type.BaseType);
            if (type is not null) parents.AddRange(type.Interfaces);
            var inherited = symbol switch
            {
                IMethodSymbol m => (ISymbol?)m.OverriddenMethod,
                IPropertySymbol p => p.OverriddenProperty,
                IEventSymbol e => e.OverriddenEvent,
                _ => null
            };
            if (inherited is not null) parents.Add(inherited);
            if (symbol.ContainingType is { } owner && type is null)
                foreach (var iface in owner.AllInterfaces)
                    foreach (var member in iface.GetMembers())
                        if (SymbolEqualityComparer.Default.Equals(owner.FindImplementationForInterfaceMember(member), symbol))
                            parents.Add(member);
            var related = parents.Select(p => p.GetDocumentationCommentId()).OfType<string>().Distinct().Order(StringComparer.Ordinal).ToArray();
            var documentation = Documentation(docs, id, related);
            var parameters = (method?.Parameters ?? (symbol as IPropertySymbol)?.Parameters ?? [])
                .Select(p => new { p.Name, type = p.Type.ToDisplayString(Signature), modifier = p.RefKind.ToString(),
                    attributes = Attributes(p), p.IsOptional, defaultValue = p.HasExplicitDefaultValue ?
                        Convert.ToString(p.ExplicitDefaultValue, CultureInfo.InvariantCulture) : null }).ToArray();
            var constraints = (method?.TypeParameters ?? type?.TypeParameters ?? []).Select(p => new {
                p.Name, p.HasConstructorConstraint, p.HasReferenceTypeConstraint, p.HasValueTypeConstraint,
                p.HasUnmanagedTypeConstraint, p.HasNotNullConstraint,
                types = p.ConstraintTypes.Select(t => t.ToDisplayString(Signature)).ToArray() }).ToArray();
            var signature = symbol.ToDisplayString(Signature);
            result.Add(id, new {
                id, signature, name = symbol.Name, kind = type?.TypeKind.ToString() ?? symbol.Kind.ToString(),
                originAssembly = symbol.ContainingAssembly.Identity.Name,
                container = symbol.ContainingType?.GetDocumentationCommentId(), ns = symbol.ContainingNamespace.ToDisplayString(),
                accessibility = symbol.DeclaredAccessibility.ToString(), symbol.IsAbstract, symbol.IsVirtual, symbol.IsStatic,
                symbol.IsSealed, isRecord = type?.IsRecord, enumType = type?.EnumUnderlyingType?.ToDisplayString(),
                isExtension = method?.IsExtensionMethod ?? false,
                returnType = method?.ReturnType.ToDisplayString(Signature),
                returnTypeId = method is null ? null : DocumentationCommentId.CreateReferenceId(method.ReturnType),
                constantValue = symbol is IFieldSymbol { HasConstantValue: true } f ?
                    Convert.ToString(f.ConstantValue, CultureInfo.InvariantCulture) : null,
                parameters, constraints, related,
                bases = type?.Interfaces.Select(t => t.ToDisplayString(Signature)).Prepend(type.BaseType?.ToDisplayString(Signature) ?? "")
                    .Where(s => s.Length > 0).Order(StringComparer.Ordinal).ToArray(),
                attributes = Attributes(symbol), returnAttributes = method?.GetReturnTypeAttributes().Select(a => a.ToString()).Order(StringComparer.Ordinal),
                documentation, example = Example(symbol), calls = calls.GetValueOrDefault(id)?.ToArray() ?? [],
                declaredIn = declarations.GetValueOrDefault(id)?.ToArray() ?? []
            });
            if (type is not null)
                foreach (var member in type.GetMembers()) Visit(member);
        }
        Visit(assembly.GlobalNamespace);
        foreach (var forwarded in assembly.GetForwardedTypes())
        {
            if (forwarded.TypeKind == TypeKind.Error)
                throw new InvalidDataException("Unresolved forwarded type: " + forwarded);
            if (!result.ContainsKey(forwarded.GetDocumentationCommentId()!)) Visit(forwarded);
        }
        return result.Values;
    }

    private static void CheckResolution(ISymbol symbol)
    {
        static bool Missing(ITypeSymbol type) => type switch
        {
            IErrorTypeSymbol => true,
            IArrayTypeSymbol array => Missing(array.ElementType),
            IPointerTypeSymbol pointer => Missing(pointer.PointedAtType),
            INamedTypeSymbol named => named.TypeArguments.Any(Missing),
            _ => false
        };
        IEnumerable<ITypeSymbol> types = symbol switch
        {
            INamedTypeSymbol t => t.Interfaces.Cast<ITypeSymbol>().Concat(t.BaseType is null ? [] : [t.BaseType])
                .Concat(t.TypeParameters.SelectMany(p => p.ConstraintTypes)),
            IMethodSymbol m => m.Parameters.Select(p => p.Type).Append(m.ReturnType)
                .Concat(m.TypeParameters.SelectMany(p => p.ConstraintTypes)),
            IPropertySymbol p => p.Parameters.Select(param => param.Type).Append(p.Type),
            IFieldSymbol f => [f.Type],
            IEventSymbol e => [e.Type],
            _ => []
        };
        if (types.Any(Missing))
            throw new InvalidDataException("Unresolved type in compiled public contract: " + symbol.GetDocumentationCommentId());
    }

    // Only supplement metadata with resolved calls. The independently successful build is the contract authority.
    private sealed record Call(string File, string Target, string Signature);

    private static Dictionary<string, SortedSet<Call>> IntegrationCalls(Request request,
        MetadataReference[] references, Dictionary<string, SortedSet<string>> declarations, CancellationToken token)
    {
        var result = new Dictionary<string, SortedSet<Call>>(StringComparer.Ordinal);
        if (request.Sources is null) return result;
        var options = new CSharpParseOptions(preprocessorSymbols: request.Defines);
        var trees = request.Sources.Select(s => CSharpSyntaxTree.ParseText(File.ReadAllText(s.Path),
            options, s.Evidence ?? "", cancellationToken: token)).ToArray();
        var source = CSharpCompilation.Create(Path.GetFileNameWithoutExtension(request.Assembly), trees, references,
            new CSharpCompilationOptions(OutputKind.DynamicallyLinkedLibrary));
        var comparer = Comparer<Call>.Create((a, b) =>
        {
            var comparison = string.CompareOrdinal(a.File, b.File);
            return comparison == 0 ? string.CompareOrdinal(a.Signature, b.Signature) : comparison;
        });
        foreach (var tree in trees.Where(t => t.FilePath.Length > 0))
        {
            var model = source.GetSemanticModel(tree);
            foreach (var node in tree.GetRoot(token).DescendantNodes().Where(n =>
                n is MemberDeclarationSyntax or VariableDeclaratorSyntax))
            {
                var declarationId = model.GetDeclaredSymbol(node, token)?.GetDocumentationCommentId();
                if (declarationId is null) continue;
                if (!declarations.TryGetValue(declarationId, out var paths))
                    declarations[declarationId] = paths = new SortedSet<string>(StringComparer.Ordinal);
                paths.Add(tree.FilePath);
            }
            foreach (var expression in tree.GetRoot(token).DescendantNodes().OfType<InvocationExpressionSyntax>())
            {
                if (model.GetSymbolInfo(expression, token).Symbol is not IMethodSymbol called) continue;
                var declaration = called.ReducedFrom ?? called;
                var ns = declaration.ContainingNamespace.ToDisplayString();
                if (!(ns.StartsWith("Microsoft.Extensions.", StringComparison.Ordinal) ||
                      ns.StartsWith("Microsoft.AspNetCore.", StringComparison.Ordinal) ||
                      ns.StartsWith("Volo.Abp.", StringComparison.Ordinal))) continue;
                var id = model.GetEnclosingSymbol(expression.SpanStart, token)?.GetDocumentationCommentId();
                var target = declaration.OriginalDefinition.GetDocumentationCommentId();
                if (id is null || target is null) continue;
                if (!result.TryGetValue(id, out var set)) result[id] = set = new SortedSet<Call>(comparer);
                set.Add(new Call(tree.FilePath, target, called.ToDisplayString()));
            }
        }
        return result;
    }

    private static bool Accessible(ISymbol symbol)
    {
        if (symbol.DeclaredAccessibility == Accessibility.Public) return true;
        if (symbol.DeclaredAccessibility is Accessibility.Protected or Accessibility.ProtectedOrInternal)
            return symbol.ContainingType is { IsSealed: false };
        return symbol switch
        {
            IMethodSymbol m => m.ExplicitInterfaceImplementations.Any(VisibleInterface),
            IPropertySymbol p => p.ExplicitInterfaceImplementations.Any(VisibleInterface),
            IEventSymbol e => e.ExplicitInterfaceImplementations.Any(VisibleInterface),
            _ => false
        };
    }

    private static string? Example(ISymbol symbol)
    {
        static string TypeName(ITypeSymbol type) => type.ToDisplayString(SymbolDisplayFormat.FullyQualifiedFormat
            .WithMiscellaneousOptions(SymbolDisplayFormat.FullyQualifiedFormat.MiscellaneousOptions |
                SymbolDisplayMiscellaneousOptions.IncludeNullableReferenceTypeModifier));
        if (symbol.DeclaredAccessibility != Accessibility.Public || symbol.ContainingType?.IsGenericType == true)
            return null;
        if (symbol is IMethodSymbol { MethodKind: MethodKind.Ordinary, IsGenericMethod: false,
                ReturnsByRef: false, ReturnsByRefReadonly: false, IsStatic: var isStatic } method &&
            !(isStatic && method.IsAbstract) && method.ReturnType.TypeKind != TypeKind.Pointer &&
            method.Parameters.All(p => p.RefKind == RefKind.None && p.Type.TypeKind != TypeKind.Pointer) &&
            method.GetAttributes().All(a => a.AttributeClass?.Name != "ObsoleteAttribute"))
        {
            var owner = TypeName(method.ContainingType);
            var args = method.Parameters.Select((p, i) => TypeName(p.Type) + " arg" + i).ToList();
            if (!isStatic) args.Insert(0, owner + " service");
            var call = (isStatic ? owner : "service") + ".@" + method.Name + "(" +
                string.Join(", ", method.Parameters.Select((_, i) => "arg" + i)) + ")";
            return $"internal static class IntegrationExample\n{{\n    internal static {TypeName(method.ReturnType)} Use({string.Join(", ", args)}) =>\n        {call};\n}}";
        }
        if (symbol is INamedTypeSymbol { IsGenericType: false } type && !type.IsRefLikeType)
            return $"internal static class IntegrationExample\n{{\n    internal static System.Type Contract => typeof({TypeName(type)});\n}}";
        return null;
    }

    private static bool VisibleInterface(ISymbol member)
    {
        for (var current = member.ContainingType; current is not null; current = current.ContainingType)
            if (current.DeclaredAccessibility != Accessibility.Public) return false;
        return true;
    }

    private static string[] Attributes(ISymbol symbol) => symbol.GetAttributes()
        .Where(a => a.AttributeClass?.ContainingNamespace.ToDisplayString() != "System.Runtime.CompilerServices" ||
                    a.AttributeClass.Name is "RequiredMemberAttribute" or "ExperimentalAttribute" or "EnumeratorCancellationAttribute")
        .Select(a => a.ToString() ?? "").Order(StringComparer.Ordinal).ToArray();

    private static object Documentation(Dictionary<string, XElement> docs, string id, string[] parents)
    {
        docs.TryGetValue(id, out var member);
        var elements = member?.Elements().ToList() ?? [];
        var unresolved = new List<string>();
        foreach (var inherit in elements.Where(x => x.Name.LocalName == "inheritdoc").ToArray())
        {
            var cref = (string?)inherit.Attribute("cref");
            var source = (cref is null ? parents : [cref]).FirstOrDefault(docs.ContainsKey);
            if (source is null) unresolved.Add(cref ?? "inheritdoc");
            else elements.AddRange(docs[source].Elements().Where(e => e.Name != "inheritdoc" && elements.All(local =>
                local.Name != e.Name || (string?)local.Attribute("name") != (string?)e.Attribute("name"))));
        }
        unresolved.AddRange(elements.SelectMany(e => e.DescendantsAndSelf().Attributes("cref"))
            .Select(a => a.Value).Where(s => s.StartsWith("!:", StringComparison.Ordinal)));
        return new { elements = elements.Select(e => e.ToString(SaveOptions.DisableFormatting)).ToArray(),
            unresolved = unresolved.Distinct().Order(StringComparer.Ordinal).ToArray() };
    }
}
